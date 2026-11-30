"""Isolated MQTT alert lifecycle; never publishes to the live broker/database."""
import json
import shutil
import socket
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from mqtt_ingest import create_client, run
from unittest.mock import patch
from store import Store, now

BROKER = shutil.which('mosquitto') or 'C:/Program Files/mosquitto/mosquitto.exe'


@unittest.skipUnless(Path(BROKER).is_file(), 'Local Mosquitto executable required')
class AlertTransportTests(unittest.TestCase):
    def test_actuator_delivery_retention_and_device_report(self):
        import paho.mqtt.client as mqtt
        with tempfile.TemporaryDirectory() as folder:
            with socket.socket() as listener:
                listener.bind(('127.0.0.1',0))
                port=listener.getsockname()[1]
            config=Path(folder)/'broker.conf'
            config.write_text(f'listener {port} 127.0.0.1\nallow_anonymous true\npersistence false\n')
            broker=subprocess.Popen([BROKER,'-c',str(config)],stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
            self.addCleanup(lambda: broker.poll() is None and broker.kill())
            store=Store(Path(folder)/'actuators.sqlite3');store.seed()
            store.control_actuator('NODE001','fan',{'mode':'ON'})
            stop=threading.Event();received=threading.Event();commands=[]
            device=mqtt.Client(mqtt.CallbackAPIVersion.VERSION2,client_id='actuator-test-device')
            device.on_connect=lambda c,*args:c.subscribe('cems/NODE001/actuators/fan/set',qos=1)
            def command(c,userdata,msg):
                payload=json.loads(msg.payload);commands.append((payload,msg.retain))
                c.publish('cems/NODE001/actuators/fan/ack',json.dumps({**payload,'status':'applied','output_on':payload['mode']=='ON','effective_mode':payload['mode'],'override_reason':'','event_time':now()}),qos=1)
                received.set()
            device.on_message=command
            with patch.dict('os.environ',{'MQTT_HOST':'127.0.0.1','MQTT_PORT':str(port),'MQTT_USERNAME':'','MQTT_TLS_CA':''}):
                worker=threading.Thread(target=run,args=(stop,store),daemon=True);worker.start()
                try:
                    for attempt in range(50):
                        try:device.connect('127.0.0.1',port);break
                        except OSError:time.sleep(.1)
                    device.loop_start();self.assertTrue(received.wait(12))
                    for attempt in range(50):
                        if store.snapshot()['actuator_control'][0]['applied_revision']==1:break
                        time.sleep(.1)
                    self.assertEqual(store.snapshot()['actuator_control'][0]['applied_revision'],1)
                    device.disconnect();device.loop_stop()
                    store.control_actuator('NODE001','fan',{'mode':'AUTO'})
                    time.sleep(6);received.clear()
                    device.connect('127.0.0.1',port);device.loop_start()
                    self.assertTrue(received.wait(5))
                    self.assertEqual(commands[-1][0]['mode'],'AUTO')
                    self.assertEqual(commands[-1][0]['revision'],2)
                    self.assertTrue(commands[-1][1])
                finally:
                    device.disconnect();device.loop_stop();stop.set();worker.join(8)
                    broker.terminate();broker.wait(5)

    def test_retained_threshold_delivery_and_device_acknowledgment(self):
        import paho.mqtt.client as mqtt
        with tempfile.TemporaryDirectory() as folder:
            with socket.socket() as listener:
                listener.bind(('127.0.0.1', 0))
                port = listener.getsockname()[1]
            config = Path(folder) / 'broker.conf'
            config.write_text(f'listener {port} 127.0.0.1\nallow_anonymous true\npersistence false\n')
            broker = subprocess.Popen([BROKER, '-c', str(config)], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            self.addCleanup(lambda: broker.poll() is None and broker.kill())
            store = Store(Path(folder) / 'settings.sqlite3')
            store.seed()
            store.save_site_settings('SITE001', dict(temperature=27, humidity_low=40, humidity_high=55))
            stop = threading.Event()
            received, versions = threading.Event(), []
            device = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2, client_id='config-test-device')
            device.on_connect = lambda c, *args: c.subscribe('cems/NODE001/config', qos=1)
            def configuration(c, userdata, msg):
                payload = json.loads(msg.payload)
                versions.append((payload, msg.retain))
                c.publish('cems/NODE001/config/ack', json.dumps({**payload, 'status': 'applied'}), qos=1)
                received.set()
            device.on_message = configuration
            with patch.dict('os.environ', {'MQTT_HOST': '127.0.0.1', 'MQTT_PORT': str(port),
                                           'MQTT_USERNAME': '', 'MQTT_TLS_CA': ''}):
                worker = threading.Thread(target=run, args=(stop, store), daemon=True)
                worker.start()
                try:
                    for attempt in range(50):
                        try:
                            device.connect('127.0.0.1', port)
                            break
                        except OSError:
                            time.sleep(0.1)
                    device.loop_start()
                    self.assertTrue(received.wait(12))
                    for attempt in range(50):
                        if store.snapshot()['node_configuration'][0]['applied_revision'] == 1:
                            break
                        time.sleep(0.1)
                    self.assertEqual(store.snapshot()['node_configuration'][0]['applied_revision'], 1)
                    device.disconnect()
                    device.loop_stop()
                    store.save_site_settings('SITE001', dict(temperature=28, humidity_low=41, humidity_high=54))
                    # Wait for the periodic outbox to update the retained broker value.
                    time.sleep(6)
                    received.clear()
                    device.connect('127.0.0.1', port)
                    device.loop_start()
                    self.assertTrue(received.wait(5))
                    self.assertEqual(versions[-1][0]['revision'], 2)
                    self.assertEqual(versions[-1][0]['temperature'], 28)
                    self.assertTrue(versions[-1][1], 'Reconnect should receive the retained configuration')
                finally:
                    device.disconnect()
                    device.loop_stop()
                    stop.set()
                    worker.join(8)
                    broker.terminate()
                    broker.wait(5)

    def test_commit_receipt_duplicate_acknowledgment_and_recovery(self):
        import paho.mqtt.client as mqtt
        with tempfile.TemporaryDirectory() as folder:
            with socket.socket() as listener:
                listener.bind(('127.0.0.1', 0))
                port = listener.getsockname()[1]
            config = Path(folder) / 'broker.conf'
            config.write_text(f'listener {port} 127.0.0.1\nallow_anonymous true\npersistence false\n')
            broker = subprocess.Popen([BROKER, '-c', str(config)], stdout=subprocess.DEVNULL,
                                      stderr=subprocess.DEVNULL)
            self.addCleanup(lambda: broker.poll() is None and broker.kill())
            store = Store(Path(folder) / 'test.sqlite3')
            store.seed()
            subscriber = create_client(store)
            device = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2, client_id='test-device')
            subscribed, receipt = threading.Event(), threading.Event()
            subscriber_ready = threading.Event()
            subscriber.on_subscribe = lambda *args: subscriber_ready.set()
            device.on_connect = lambda c, *args: c.subscribe('cems/NODE001/receipts', qos=1)
            device.on_subscribe = lambda *args: subscribed.set()
            received = []
            def on_message(client, userdata, msg):
                received.append(json.loads(msg.payload))
                receipt.set()
            device.on_message = on_message
            try:
                for attempt in range(30):
                    try:
                        subscriber.connect('127.0.0.1', port)
                        break
                    except OSError:
                        if attempt == 29:
                            raise
                        time.sleep(0.1)
                subscriber.loop_start()
                device.connect('127.0.0.1', port)
                device.loop_start()
                self.assertTrue(subscriber_ready.wait(5))
                self.assertTrue(subscribed.wait(5))
                def publish(payload):
                    receipt.clear()
                    device.publish('cems/NODE001/messages', json.dumps(payload), qos=1).wait_for_publish(5)
                    self.assertTrue(receipt.wait(5), 'Backend storage receipt missing')
                    self.assertEqual(received[-1], {'message_id': payload['message_id'], 'status': 'stored'})
                alert = dict(message_id='A-mqtt-open', alert_id='A-mqtt', node_id='NODE001',
                             message_type='alert', alert_type='POWER_LOSS', severity='CRITICAL',
                             event_time=now(), priority=2, message='Mains power lost (PC817 input confirmed).')
                publish(alert)
                self.assertEqual(store.snapshot()['alert'][0]['status'], 'ACTIVE')
                self.assertEqual(store.snapshot()['power_state'][0]['lost'], 1)
                self.assertEqual(store.snapshot()['latest'], [])
                store.acknowledge('A-mqtt')
                publish(alert)
                self.assertEqual(store.snapshot()['alert'][0]['status'], 'ACKNOWLEDGED')
                publish(dict(message_id='A-mqtt-close', alert_id='A-mqtt', node_id='NODE001',
                             message_type='resolution', event_time=now(), priority=2))
                snapshot = store.snapshot()
                self.assertEqual(len(snapshot['alert']), 1)
                self.assertEqual(snapshot['alert'][0]['status'], 'RESOLVED')
                self.assertEqual(snapshot['power_state'][0]['lost'], 0)
                self.assertEqual(len(snapshot['message_delivery']), 2)
            finally:
                device.disconnect()
                device.loop_stop()
                subscriber.disconnect()
                subscriber.loop_stop()
                broker.terminate()
                broker.wait(timeout=5)


if __name__ == '__main__':
    unittest.main()
