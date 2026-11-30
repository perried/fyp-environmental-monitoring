"""One controlled NODE001 priority/recovery demonstration on an isolated broker/DB.

Requires production ingestion and its port-1883 broker to be stopped first.
Run after uploading the demo build: python backend/run_priority_hardware.py
The runner sends serial simulation commands only; it never flashes the device.
"""
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import re
import socket
import subprocess
import threading
import time

import paho.mqtt.client as mqtt
import serial
from mqtt_ingest import create_client
from store import Store

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / 'node/evaluation/objective2/priority-demo'


def utc():
    return datetime.now(timezone.utc).isoformat()


def main():
    # Fail before touching a device if the production broker is still listening.
    try:
        with socket.create_connection(('127.0.0.1', 1883), timeout=.2):
            raise RuntimeError('Port 1883 is occupied; reserve the broker for this isolated test first.')
    except (ConnectionRefusedError, TimeoutError, OSError) as exc:
        if isinstance(exc, RuntimeError):
            raise
    for name in ('MQTT_USERNAME', 'MQTT_PASSWORD', 'MQTT_TLS_CA'):
        os.environ[name] = ''
    store = Store(OUT / 'demo.sqlite3')
    broker = backend = observer = uart = None
    reader_stop = threading.Event()
    reader = None
    metrics = []
    serial_lines = []
    wire = []
    log_lock = threading.Lock()
    broker_log = (OUT / 'broker.log').open('w', encoding='utf-8')
    serial_log = (OUT / 'serial.log').open('w', encoding='utf-8')
    wire_log = (OUT / 'wire.jsonl').open('w', encoding='utf-8')

    def start_broker():
        process = subprocess.Popen(['C:/Program Files/mosquitto/mosquitto.exe', '-c', str(OUT / 'broker.conf')],
                                   stdout=broker_log, stderr=subprocess.STDOUT,
                                   creationflags=subprocess.CREATE_NO_WINDOW)
        deadline = time.monotonic() + 10
        last_failed = None
        while time.monotonic() < deadline:
            probe_start = utc()
            try:
                with socket.create_connection(('192.168.137.1', 1883), timeout=.1):
                    return process, dict(last_failed_probe=last_failed, first_success_probe_started=probe_start,
                                         first_success_probe_completed=utc())
            except OSError:
                last_failed = probe_start
                time.sleep(.05)
        process.terminate()
        process.wait(5)
        raise RuntimeError('Isolated broker did not become reachable.')

    def start_backend():
        ready = threading.Event()
        client = create_client(store)
        client.on_subscribe = lambda *args: ready.set()
        client.connect('127.0.0.1', 1883)
        client.loop_start()
        if not ready.wait(10):
            client.disconnect(); client.loop_stop()
            raise RuntimeError('Isolated ingestion subscription did not become ready.')
        return client

    def wait_for(predicate, seconds, label):
        deadline = time.monotonic() + seconds
        while time.monotonic() < deadline:
            if predicate():
                return
            time.sleep(.1)
        raise RuntimeError('Timed out: ' + label)

    try:
        broker, _ = start_broker()
        backend = start_backend()
        observer_ready = threading.Event()
        observer = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2, client_id='objective2-priority-observer')
        observer.on_connect = lambda c, *args: c.subscribe([('cems/NODE001/messages', 0), ('cems/NODE001/receipts', 0)])
        observer.on_subscribe = lambda *args: observer_ready.set()

        def observed(c, u, msg):
            payload = json.loads(msg.payload)
            row = dict(observed_at=utc(), topic=msg.topic, payload=payload)
            with log_lock:
                wire.append(row)
                wire_log.write(json.dumps(row) + '\n'); wire_log.flush()

        observer.on_message = observed
        observer.connect('127.0.0.1', 1883); observer.loop_start()
        if not observer_ready.wait(10):
            raise RuntimeError('Observer subscription not ready.')
        uart = serial.Serial(port=None, baudrate=115200, timeout=.2)
        uart.dtr = False; uart.rts = False; uart.port = 'COM5'; uart.open()

        def read_serial():
            while not reader_stop.is_set():
                line = uart.readline().decode('utf-8', errors='replace').strip()
                if not line:
                    continue
                with log_lock:
                    serial_lines.append(line)
                    serial_log.write(utc() + ' ' + line + '\n'); serial_log.flush()
                    match = re.search(r'Objective2: generated=(\d+) stored=(\d+) acked=(\d+) rejected=(\d+) queue=(\d+) available=(\d+)', line)
                    if match:
                        metrics.append(dict(zip(('generated', 'stored', 'acked', 'rejected', 'queue', 'available'), map(int, match.groups()))))

        reader = threading.Thread(target=read_serial, daemon=True); reader.start()
        wait_for(lambda: metrics and metrics[-1]['available'] == 1 and metrics[-1]['queue'] == 0
                 and any('UTC=READY broker=UP' in line for line in serial_lines), 45, 'healthy empty demo queue and clock')
        initial_metrics = dict(metrics[-1])
        print('Demo baseline healthy: LittleFS available, queue empty, UTC ready.', flush=True)
        backend.disconnect(); backend.loop_stop(); backend = None
        broker.terminate(); broker.wait(5); broker = None
        # Verify the service is unavailable before queuing the four synthetic events.
        try:
            with socket.create_connection(('192.168.137.1', 1883), timeout=.2):
                raise RuntimeError('Broker did not stop.')
        except OSError:
            pass
        time.sleep(3)
        commands_sent_at = utc()
        uart.write(b'4312'); uart.flush()
        wait_for(lambda: metrics and metrics[-1]['stored'] >= initial_metrics['stored'] + 4
                 and metrics[-1]['queue'] >= 4 and metrics[-1]['available'] == 1, 25, 'four simulated events committed offline')
        pending_metrics = dict(metrics[-1])
        observer_ready.clear()
        # This failed independent probe provides a conservative pre-restoration bound.
        restoration_lower_bound = utc()
        try:
            with socket.create_connection(('192.168.137.1', 1883), timeout=.1):
                raise RuntimeError('Unexpected broker before restoration.')
        except OSError:
            pass
        broker, bracket = start_broker()
        bracket['conservative_lower_bound'] = restoration_lower_bound
        (OUT / 'restoration-probes.json').write_text(json.dumps(bracket, indent=2), encoding='utf-8')
        if not observer_ready.wait(10):
            raise RuntimeError('Observer did not reconnect.')
        backend = start_backend()

        def synthetic_messages():
            return {r['payload']['message_id']: r['payload'] for r in wire
                    if r['topic'].endswith('/messages') and r['payload'].get('simulated')
                    and r['payload'].get('message_id', '').startswith('SIM-')}

        def receipts():
            return {r['payload']['message_id'] for r in wire if r['topic'].endswith('/receipts')
                    and r['payload'].get('status', '').lower() == 'stored'}

        wait_for(lambda: len(synthetic_messages()) == 4 and set(synthetic_messages()) <= receipts(), 60, 'four storage receipts')
        wait_for(lambda: metrics and metrics[-1]['queue'] == 0, 25, 'durable queue drain')
        messages = synthetic_messages()
        with store.connect() as db:
            placeholders = ','.join('?' for _ in messages)
            records = [dict(r) for r in db.execute('SELECT rowid,* FROM message_delivery WHERE message_id IN (' + placeholders + ') ORDER BY rowid', tuple(messages))]
            counts = {i: db.execute('SELECT count(*) FROM message_delivery WHERE message_id=?', (i,)).fetchone()[0] for i in messages}
        first_transmissions = []
        for row in wire:
            if row['topic'].endswith('/messages') and row['payload'].get('message_id') in messages:
                if row['payload']['message_id'] not in [r['message_id'] for r in first_transmissions]:
                    first_transmissions.append(row['payload'])
        parse = lambda t: datetime.fromisoformat(t.replace('Z', '+00:00'))
        latencies = {r['message_id']: (parse(r['received_at']) - parse(restoration_lower_bound)).total_seconds()
                     for r in records if r['priority'] == 1}
        persistence_order = [r['priority'] for r in records]
        transmission_order = [r['priority'] for r in first_transmissions]
        emergency_types = [r.get('alert_type') for r in first_transmissions if r['priority'] == 1]
        passed = (persistence_order == transmission_order == [1, 1, 2, 3]
                  and emergency_types == ['SMOKE', 'POWER_LOSS'] and all(n == 1 for n in counts.values())
                  and len(latencies) == 2 and max(latencies.values()) < 60 and metrics[-1]['queue'] == 0)
        result = dict(passed=passed, scope='One physical ESP32 four-message synthetic demonstration; Wi-Fi stays on, broker restored',
                      commands='4312', commands_sent_at=commands_sent_at, initial_metrics=initial_metrics,
                      pending_metrics=pending_metrics, final_metrics=dict(metrics[-1]), messages=messages,
                      records=records, persistence_priorities=persistence_order, observed_transmission_priorities=transmission_order,
                      emergency_fifo=emergency_types, storage_row_counts=counts, acknowledged_ids=sorted(set(messages) & receipts()),
                      restoration_bracket=bracket, conservative_priority1_latency_seconds=latencies,
                      limits=['TCP probe brackets hotspot-address broker availability; does not time Wi-Fi radio restoration.',
                              'Controlled four-synthetic-message backlog; incidental non-synthetic records remain in wire/serial logs.',
                              'Simulation tests delivery priority, not physical smoke/temperature sensing or actuator behavior.'])
        (OUT / 'result.json').write_text(json.dumps(result, indent=2), encoding='utf-8')
        print(json.dumps({k: result[k] for k in ('passed', 'persistence_priorities', 'observed_transmission_priorities', 'emergency_fifo', 'conservative_priority1_latency_seconds', 'final_metrics')}, indent=2), flush=True)
        if not passed:
            raise RuntimeError('Final demonstration did not meet its criteria; inspect result.json.')
    finally:
        reader_stop.set()
        if reader:
            reader.join(2)
        if uart:
            uart.close()
        for client in (backend, observer):
            if client:
                client.disconnect(); client.loop_stop()
        if broker:
            broker.terminate(); broker.wait(5)
        broker_log.close(); serial_log.close(); wire_log.close()


if __name__ == '__main__':
    main()
