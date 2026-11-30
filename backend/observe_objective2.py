"""Read-only NODE001 MQTT evidence for a manual Objective 2 outage experiment.

Run: python backend/observe_objective2.py --output node/evaluation/objective2/backend-outage-wire.jsonl
Subscribes only; never sends storage receipts or changes the device.
"""
import argparse
from datetime import datetime, timezone
import json
from pathlib import Path
import time
import uuid

import paho.mqtt.client as mqtt


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', required=True)
    parser.add_argument('--duration', type=float, default=1200)
    args = parser.parse_args()
    output = Path(args.output)
    output.parent.mkdir(parents=True, exist_ok=True)
    with output.open('x', encoding='utf-8') as evidence:
        def record(kind, **fields):
            row = dict(observed_at=datetime.now(timezone.utc).isoformat(), kind=kind, **fields)
            evidence.write(json.dumps(row) + '\n')
            evidence.flush()

        client = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2,
                             client_id='objective2-observer-' + uuid.uuid4().hex[:12])

        def connected(client, userdata, flags, reason_code, properties):
            record('connection', reason=str(reason_code))
            if reason_code == 0:
                client.subscribe([('cems/NODE001/messages', 0), ('cems/NODE001/receipts', 0)])

        def subscribed(client, userdata, mid, reason_codes, properties):
            record('subscribed', reasons=[str(code) for code in reason_codes])
            print('Read-only MQTT observer subscribed.', flush=True)

        def message(client, userdata, msg):
            try:
                payload = json.loads(msg.payload)
            except (ValueError, UnicodeDecodeError):
                record('invalid_json', topic=msg.topic)
                return
            record('message', topic=msg.topic, payload=payload)
            if payload.get('priority') == 1:
                print('Observed priority-1 ' + payload.get('message_type', 'message'), flush=True)

        client.on_connect = connected
        client.on_subscribe = subscribed
        client.on_message = message
        client.connect('127.0.0.1', 1883)
        deadline = time.monotonic() + args.duration
        try:
            while time.monotonic() < deadline:
                if client.loop(timeout=1) != mqtt.MQTT_ERR_SUCCESS:
                    raise ConnectionError('Observer lost broker connection')
        finally:
            record('observer_stopped')
            client.disconnect()


if __name__ == '__main__':
    main()
