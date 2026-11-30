"""Optional MQTT transport. HTTP ingestion and this subscriber share the same validator."""
import logging
import json
import os
import sqlite3
import threading
import time
import re
from store import Store, Invalid


def clock_reply(store, payload, node_id):
    """Local clock bootstrap; does not ingest telemetry or update node liveness."""
    if (not isinstance(payload, dict) or set(payload) != {'schema_version', 'node_id', 'request_id'}
            or type(payload['schema_version']) is not int or payload['schema_version'] != 1
            or payload['node_id'] != node_id or not isinstance(payload['request_id'], str)
            or not re.fullmatch(r'[0-9a-f]{32}-[0-9]{1,10}', payload['request_id'])):
        raise Invalid('Invalid clock request identity/version/nonce.')
    with store.connect() as db:
        enabled = db.execute("SELECT 1 FROM node n JOIN site s USING(site_id) WHERE n.node_id=? AND n.enabled=1 AND s.enabled=1 AND s.data_source='device'", (node_id,)).fetchone()
    if not enabled:
        raise Invalid('Clock requests require an enabled physical node/site.')
    epoch_ms = time.time_ns() // 1_000_000
    if not 1704067200000 <= epoch_ms < 4102444800000:
        raise Invalid('Server clock outside supported 2024-2099 range.')
    return {**payload, 'epoch_ms': epoch_ms}


def create_client(store):
    import paho.mqtt.client as mqtt
    client = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2, client_id='cems-ingestion', clean_session=False, manual_ack=True)
    if os.getenv('MQTT_USERNAME'):
        client.username_pw_set(os.environ['MQTT_USERNAME'], os.environ['MQTT_PASSWORD'])
    if os.getenv('MQTT_TLS_CA'):
        client.tls_set(ca_certs=os.environ['MQTT_TLS_CA'])

    def connected(client, userdata, flags, reason_code, properties):
        if reason_code == 0:
            client.subscribe('cems/+/messages', qos=2)
            client.subscribe('cems/+/config/ack', qos=1)
            client.subscribe('cems/+/actuators/+/ack', qos=1)
            client.subscribe('cems/+/smoke/reset/ack', qos=1)
            client.subscribe('cems/+/time/request', qos=0)
            logging.info('MQTT ingestion connected; subscribing to cems/+/messages')
        else:
            logging.error('MQTT ingestion refused: %s', reason_code)
            client.disconnect()

    def message(client, userdata, msg):
        try:
            parts = msg.topic.split('/')
            if len(parts) == 4 and parts[0] == 'cems' and parts[2:] == ['time', 'request']:
                if msg.retain:
                    raise Invalid('Retained clock requests are not accepted.')
                reply = clock_reply(store, json.loads(msg.payload), parts[1])
                client.publish(f'cems/{parts[1]}/time/response', json.dumps(reply), qos=0, retain=False)
                client.ack(msg.mid, msg.qos)
                return
            if len(parts) == 5 and parts[2:] == ['smoke','reset','ack']:
                payload = json.loads(msg.payload)
                if store.smoke_reset_ack(payload, parts[1]):
                    client.publish(f'cems/{parts[1]}/smoke/reset/set', b'', qos=1, retain=True)
                client.ack(msg.mid, msg.qos)
                return
            if len(parts) == 5 and parts[2] == 'actuators' and parts[4] == 'ack':
                store.actuator_ack(json.loads(msg.payload), parts[1], parts[3])
                client.ack(msg.mid, msg.qos)
                return
            if msg.topic.endswith('/config/ack'):
                store.configuration_ack(json.loads(msg.payload), msg.topic.split('/')[1])
                client.ack(msg.mid, msg.qos)
                return
            store.ingest(msg.payload, qos=msg.qos, expected_node=msg.topic.split('/')[1])
        except (Invalid, ValueError):
            logging.exception('Rejected MQTT message on %s; correct the payload before replay', msg.topic)
            client.ack(msg.mid, msg.qos)
        except Exception:
            logging.exception('Persistence failure; stopping without acknowledgment for broker redelivery')
            client.disconnect()
            raise
        else:
            client.ack(msg.mid, msg.qos)
            payload = json.loads(msg.payload)
            if payload.get('message_type') in ('alert', 'resolution', 'telemetry', 'heartbeat'):
                # Application receipt follows durable commit (including deduplicated retries).
                # Lost receipts are repaired by the node resending the same immutable event.
                client.publish(f"cems/{payload['node_id']}/receipts",
                               json.dumps({'message_id': payload['message_id'], 'status': 'stored'}),
                               qos=1, retain=False)
    client.on_connect = connected
    client.on_message = message
    return client


def run(stop, store):
    """Retry connection/storage failures without blocking the dashboard."""
    while not stop.is_set():
        client = None
        try:
            client = create_client(store)
            client.connect(os.getenv('MQTT_HOST', '127.0.0.1'), int(os.getenv('MQTT_PORT', '1883')))
            last_config = 0
            while not stop.is_set():
                if client.loop(timeout=1.0) != 0:
                    raise ConnectionError('MQTT connection lost')
                if time.monotonic() - last_config >= 5:
                    for config in store.configuration_messages():
                        client.publish(f"cems/{config['node_id']}/config", json.dumps(config), qos=1, retain=True)
                    for reset in store.smoke_reset_messages():
                        client.publish(f"cems/{reset['node_id']}/smoke/reset/set", json.dumps(reset), qos=1, retain=True)
                    for command in store.actuator_messages():
                        client.publish(f"cems/{command['node_id']}/actuators/{command['actuator']}/set", json.dumps(command), qos=1, retain=True)
                    last_config = time.monotonic()
        except Exception:
            logging.exception('MQTT ingestion unavailable; retrying in 5 seconds')
        finally:
            if client is not None:
                client.disconnect()
        stop.wait(5)


def main():
    from server import load_env
    load_env()
    logging.basicConfig(level=logging.INFO)
    stop = threading.Event()
    try:
        run(stop, Store())
    except KeyboardInterrupt:
        stop.set()


if __name__ == '__main__':
    main()
