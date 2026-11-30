"""Isolated real MQTT/SQLite smoke reset using production C++ wire envelopes.

No operational broker, database, ESP32, or physical output is used.
"""
import json
import os
from pathlib import Path
import socket
import subprocess
import sys
import tempfile
import threading
import time
from unittest.mock import patch
import paho.mqtt.client as mqtt

ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT/'backend'))
from store import Store,now
from mqtt_ingest import create_client
OUT=ROOT/'node/evaluation/manual-smoke-20261122'
OUT.mkdir(exist_ok=True)
env={**os.environ,'ZIG_GLOBAL_CACHE_DIR':str(ROOT/'node/tests/.cache/global'),
     'ZIG_LOCAL_CACHE_DIR':str(ROOT/'node/tests/.cache/local')}
subprocess.run([str(ROOT/'node/tests/.toolchain/ziglang/zig.exe'),'c++','-std=c++17',
                '-I',str(ROOT/'node/tests/objective2-host'),str(ROOT/'node/tests/manual_smoke_wire.cpp'),
                '-o',str(ROOT/'node/tests/manual_smoke_wire.exe'),'-O1'],env=env,check=True)
wire=subprocess.check_output([str(ROOT/'node/tests/manual_smoke_wire.exe')],text=True)
(OUT/'native-smoke-wire.log').write_text(wire)
opened=json.loads(next(line[5:] for line in wire.splitlines() if line.startswith('OPEN ')))
closed=json.loads(next(line[6:] for line in wire.splitlines() if line.startswith('CLOSE ')))

def until(predicate,seconds=8):
    end=time.monotonic()+seconds
    while time.monotonic()<end:
        if predicate():return
        time.sleep(.02)
    raise AssertionError('Timed out awaiting isolated MQTT evidence')

with tempfile.TemporaryDirectory() as folder:
    folder=Path(folder)
    with socket.socket() as reserve:reserve.bind(('127.0.0.1',0));port=reserve.getsockname()[1]
    config=folder/'mosquitto.conf'
    config.write_text(f'listener {port} 127.0.0.1\nallow_anonymous true\npersistence false\n')
    broker=subprocess.Popen(['C:/Program Files/mosquitto/mosquitto.exe','-c',str(config)],
                            stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,
                            creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
    backend=device=None
    try:
        def listening():
            try:
                with socket.create_connection(('127.0.0.1',port),timeout=.1):return True
            except OSError:return False
        until(listening)
        store=Store(folder/'test.db');store.seed()
        ready=threading.Event();device_ready=threading.Event();receipts=set();commands=[]
        with patch.dict(os.environ,{'MQTT_USERNAME':'','MQTT_TLS_CA':''}):backend=create_client(store)
        backend.on_subscribe=lambda *args:ready.set()
        backend.connect('127.0.0.1',port);backend.loop_start();assert ready.wait(5)
        device=mqtt.Client(mqtt.CallbackAPIVersion.VERSION2,client_id='isolated-smoke-node')
        def connected(client,*args):
            client.subscribe('cems/NODE001/receipts',qos=1)
            client.subscribe('cems/NODE001/smoke/reset/set',qos=1)
        def received(client,userdata,message):
            if not message.payload:return
            payload=json.loads(message.payload)
            if message.topic.endswith('/receipts'):receipts.add(payload['message_id'])
            else:commands.append(payload)
        device.on_connect=connected;device.on_subscribe=lambda *args:device_ready.set();device.on_message=received
        device.connect('127.0.0.1',port);device.loop_start();assert device_ready.wait(5)
        def send(payload):
            device.publish('cems/NODE001/messages',json.dumps(payload),qos=1).wait_for_publish(5)
            until(lambda:payload['message_id'] in receipts)
        def status():return store.snapshot()['alert'][0]['status']
        send(opened);assert status()=='ACTIVE'
        legacy={k:v for k,v in closed.items() if k!='manual_reset'};legacy['message_id']='legacy-auto-close'
        send(legacy);assert status()=='ACTIVE'
        off=store.control_actuator('NODE001','buzzer',{'mode':'OFF'});assert status()=='ACTIVE'
        store.clear_alert(opened['alert_id'],{'reason':'Isolated inspection: MQ-2 validated clear'})
        command=store.smoke_reset_messages()[0]
        backend.publish('cems/NODE001/smoke/reset/set',json.dumps(command),qos=1,retain=True)
        until(lambda:any(c['revision']==command['revision'] for c in commands))
        rejected={**command,'status':'rejected','error':'smoke_not_clear','event_time':now()}
        device.publish('cems/NODE001/smoke/reset/ack',json.dumps(rejected),qos=1)
        until(lambda:store.snapshot()['smoke_reset'][0]['last_error']=='smoke_not_clear')
        assert status()=='ACTIVE' and not store.smoke_reset_messages()
        store.clear_alert(opened['alert_id'],{'reason':'Isolated inspection: MQ-2 validated clear'})
        command=store.smoke_reset_messages()[0]
        backend.publish('cems/NODE001/smoke/reset/set',json.dumps(command),qos=1,retain=True)
        until(lambda:any(c['revision']==command['revision'] for c in commands))
        send(closed);assert status()=='RESOLVED'
        applied={**command,'status':'applied','error':'','event_time':now()}
        device.publish('cems/NODE001/smoke/reset/ack',json.dumps(applied),qos=1)
        until(lambda:store.snapshot()['smoke_reset'][0]['applied_revision']==command['revision'])
        control=store.snapshot()['actuator_control'][0];assert control['mode']=='AUTO' and control['expires_at']==0
        send(opened);send(closed)
        final=store.snapshot();assert len(final['alert'])==1 and final['alert'][0]['resolution_source']=='manual'
        assert final['counts']['message_delivery']==3
        result=dict(scope='Production C++ queue envelopes, real isolated MQTT/SQLite, simulated node reset acknowledgments; no ESP32 outputs',
                    automatic_smoke_clear_ignored=True,unsafe_reset_keeps_alert=True,explicit_reset_resolves=True,
                    buzzer_override_cancelled=True,unique_alerts=1,unique_message_deliveries=3,
                    manual_override_seconds=300,reset_requests=2,duplicate_logical_alerts=0)
        (OUT/'software-reset-integration.json').write_text(json.dumps(result,indent=2));print(json.dumps(result))
    finally:
        for client in (device,backend):
            if client:client.disconnect();client.loop_stop()
        broker.terminate();broker.wait(5)
