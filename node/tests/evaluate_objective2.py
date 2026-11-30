"""Production firmware queue + isolated real MQTT/SQLite Objective 2 experiment.
Uses host LittleFS fault stubs, never a connected ESP32 or the live broker/database.
"""
import argparse
import json
import os
import re
from pathlib import Path
import shutil
import socket
import subprocess
import sys
import tempfile
import threading
import time
from unittest.mock import patch

ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT/'backend'))
from mqtt_ingest import create_client
from store import Store
import paho.mqtt.client as mqtt

p=argparse.ArgumentParser(description=__doc__)
p.add_argument('--skip-build',action='store_true',help='Use a previously compiled host harness')
p.add_argument('--output', type=Path, default=ROOT/'node/evaluation/objective2', help='Evidence directory; use a new directory for a new run')
a=p.parse_args()
out=a.output;out.mkdir(parents=True,exist_ok=True)
if not a.skip_build:
 zig=os.environ.get('ZIG_EXE',str(ROOT/'node/tests/.toolchain/ziglang/zig.exe'))
 env={**os.environ,'ZIG_GLOBAL_CACHE_DIR':str(ROOT/'node/tests/.cache/global'),'ZIG_LOCAL_CACHE_DIR':str(ROOT/'node/tests/.cache/local')}
 subprocess.run([zig,'c++','-std=c++17','-DCEMS_OBJECTIVE2_SIMULATION=1','-I',str(ROOT/'node/tests/objective2-host'),str(ROOT/'node/tests/objective2_runner.cpp'),'-o',str(ROOT/'node/tests/objective2_runner.exe'),'-O1'],env=env,check=True)
# Compile and exercise the actual sender against deterministic FreeRTOS/MQTT stubs.
if not a.skip_build:
 subprocess.run([zig,'c++','-std=c++17','-I',str(ROOT/'node/tests/objective2-host'),str(ROOT/'node/tests/objective2_sender_runner.cpp'),'-o',str(ROOT/'node/tests/objective2_sender_runner.exe'),'-O1'],env=env,check=True)
senderlog=subprocess.check_output([str(ROOT/'node/tests/objective2_sender_runner.exe')],text=True)
(out/'sender-host.log').write_text(senderlog)
broker_exe=shutil.which('mosquitto') or 'C:/Program Files/mosquitto/mosquitto.exe'
with tempfile.TemporaryDirectory() as folder:
 with socket.socket() as s:s.bind(('127.0.0.1',0));port=s.getsockname()[1]
 config=Path(folder)/'broker.conf';config.write_text(f'listener {port} 127.0.0.1\nallow_anonymous true\npersistence false\n')
 store=Store(Path(folder)/'test.db');store.seed()
 def start_broker():
  process=subprocess.Popen([broker_exe,'-c',str(config)],stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
  for _ in range(100):
   try:
    with socket.create_connection(('127.0.0.1',port),timeout=.1):return process,time.perf_counter()
   except OSError:time.sleep(.05)
  process.terminate();raise RuntimeError('Test broker did not start')
 # Establish and then stop the broker; queue generation/recovery executes while it is down.
 broker,_=start_broker();broker.terminate();broker.wait(5)
 wirelog=subprocess.check_output([str(ROOT/'node/tests/objective2_runner.exe')],text=True)
 (out/'firmware-host.log').write_text(wirelog)
 groups=int(re.search(r'PASS (\d+)',wirelog)[1])
 cuts=int(re.search(r'CUT_POINTS (\d+)',wirelog)[1])
 events=[json.loads(line[5:]) for line in wirelog.splitlines() if line.startswith('WIRE ')]
 assert len(events)==4 and [e['priority'] for e in events]==[1,1,2,3]
 broker,restored=start_broker()
 subscriber=device=None
 try:
  with patch.dict(os.environ,{'MQTT_USERNAME':'','MQTT_TLS_CA':''}):subscriber=create_client(store)
  backend_ready=threading.Event();device_ready=threading.Event();receipt=threading.Event()
  subscriber.on_subscribe=lambda *args:backend_ready.set()
  subscriber.connect('127.0.0.1',port);subscriber.loop_start()
  device=mqtt.Client(mqtt.CallbackAPIVersion.VERSION2,client_id='objective2-test-node')
  device.on_connect=lambda c,*args:c.subscribe('cems/NODE001/receipts',qos=1)
  device.on_subscribe=lambda *args:device_ready.set()
  confirmed={};suppressed=[False];attempts=0
  def received(c,u,msg):
   data=json.loads(msg.payload)
   if data['status']!='stored':return
   if data['message_id']==events[0]['message_id'] and not suppressed[0]:
    suppressed[0]=True;return # Drop first application receipt AFTER SQLite commit.
   confirmed[data['message_id']]=time.perf_counter()-restored;receipt.set()
  device.on_message=received;device.connect('127.0.0.1',port);device.loop_start()
  assert backend_ready.wait(5) and device_ready.wait(5)
  for event in events:
   receipt.clear()
   device.publish('cems/NODE001/messages',json.dumps(event),qos=0);attempts+=1
   if event is events[0]:
    assert not receipt.wait(.3);assert suppressed[0]
    # Firmware policy retries the unchanged ID after 2 seconds.
    time.sleep(1.7);device.publish('cems/NODE001/messages',json.dumps(event),qos=0);attempts+=1
   assert receipt.wait(5),event['message_id']
   assert event['message_id'] in confirmed
  snapshot=store.snapshot()
  assert len(snapshot['alert'])==3 and len(snapshot['message_delivery'])==4
  with store.connect() as db:
   order=[r[0] for r in db.execute('SELECT priority FROM message_delivery ORDER BY rowid')]
  assert order==[1,1,2,3]
  critical=[e for e in events if e['priority']<3]
  max_latency=max(confirmed[e['message_id']] for e in critical)
  assert max_latency<60
  results=dict(scope='Software experiment: production C++ queue with in-memory LittleFS fault stubs; real isolated Mosquitto and SQLite; no ESP32 hardware',
   generated=4,stored_locally=4,acknowledged_unique=len(confirmed),delivery_success_percent=len(confirmed)/len(events)*100,
   critical_generated=len(critical),critical_acknowledged=sum(e['message_id'] in confirmed for e in critical),
   max_critical_reconnection_to_receipt_seconds=round(max_latency,6),
   per_message_reconnection_to_receipt_seconds={k:round(v,6) for k,v in confirmed.items()},
   retry_count=attempts-len(events),priority_order=order,priority_correct=True,duplicate_logical_alerts=0,
   host_scenario_groups=groups,sender_scenario_groups=4,short_write_cut_points=cuts,queue_capacity=32,emergency_reserved_slots=16,
   restart_recovery='Host-tested committed queue and active episodes; physical flash not tested')
  (out/'results.json').write_text(json.dumps(results,indent=2))
  (out/'Report.md').write_text(f'''# Objective 2 observed software experiment — {time.strftime('%d %B %Y')}

{results['scope']}.

| Measurement | Observed |
|---|---|
| Generated / locally committed / unique receipts | 4 / 4 / {len(confirmed)} |
| Delivery success (unique receipts / generated × 100) | {results['delivery_success_percent']:.0f}% |
| Critical alert delivery | {results['critical_acknowledged']}/{len(critical)} |
| Maximum critical broker-restoration-to-receipt latency | {max_latency:.3f} s |
| Persistence order | {order} |
| Lost application receipts / retries | 1 / {attempts-len(events)} |
| Duplicate logical dashboard alerts | 0 |
| Production C++ queue / sender host scenario groups | {groups} / 4 passed |
| Queue capacity / priority-1 reserve | 32 / 16 slots |
| Interrupted-write byte cut points | {cuts} |

Receipt latency is a conservative upper bound on confirmed NOC persistence: the receipt follows the SQLite FULL-synchronous commit. Start time is the isolated broker becoming reachable, before client reconnection/subscriptions. This is not ESP32 Wi-Fi recovery timing.

The actual C++ queue executes priority/FIFO delivery, unknown-clock capture, reserve/full behavior, committed recovery, every byte boundary of a short checkpoint write, rename/remove failures, CRC recovery, mount failure, and failed acknowledgment checkpoints. The host adapter models filesystem calls in memory. It does not prove LittleFS flash atomicity, wear, physical power-cut behavior, RF recovery, or local sampling/actuator timing. Firmware-host.log contains the immutable envelopes consumed by the real MQTT/SQLite experiment.

No live database, operational broker or device is used. Run the physical A–G procedure in ../../OBJECTIVE2.md before claiming hardware acceptance.
''',encoding='utf-8')
  print(json.dumps(results,indent=2))
 finally:
  if device:device.disconnect();device.loop_stop()
  if subscriber:subscriber.disconnect();subscriber.loop_stop()
  broker.terminate();broker.wait(5)
