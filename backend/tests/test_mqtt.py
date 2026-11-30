import sys
from pathlib import Path
import threading
import json
import tempfile
import unittest
from unittest.mock import Mock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import mqtt_ingest
from store import Invalid, Store, now
from server import DashboardServer
from http.server import BaseHTTPRequestHandler


class MqttTests(unittest.TestCase):
    def test_clock_reply_matches_nonce_without_ingesting_or_marking_live(self):
        with tempfile.TemporaryDirectory() as folder:
            store = Store(Path(folder) / 'clock.sqlite3')
            store.seed()
            client = mqtt_ingest.create_client(store)
            wire = Mock()
            payload = dict(schema_version=1, node_id='NODE001', request_id='a' * 32 + '-1')
            before = store.snapshot()
            with patch('mqtt_ingest.time.time_ns', return_value=1795096800123000000):
                client.on_message(wire, None, Mock(payload=json.dumps(payload).encode(), qos=0,
                    topic='cems/NODE001/time/request', mid=1, retain=False))
            wire.publish.assert_called_once_with('cems/NODE001/time/response',
                json.dumps({**payload, 'epoch_ms': 1795096800123}), qos=0, retain=False)
            after = store.snapshot()
            for key in ('node', 'latest', 'message_delivery', 'alert'):
                self.assertEqual(before[key], after[key])

    def test_clock_request_rejects_bad_identity_nonce_version_and_disabled_nodes(self):
        with tempfile.TemporaryDirectory() as folder:
            store = Store(Path(folder) / 'clock.sqlite3')
            store.seed()
            base = dict(schema_version=1, node_id='NODE001', request_id='b' * 32 + '-2')
            for changes in ({'node_id': 'NODE002'}, {'schema_version': True},
                            {'schema_version': 2}, {'request_id': 'old'}, {'extra': 1}):
                with self.subTest(changes=changes), self.assertRaises(Invalid):
                    mqtt_ingest.clock_reply(store, {**base, **changes}, 'NODE001')
            with store.connect() as db:
                db.execute("UPDATE node SET enabled=0 WHERE node_id='NODE001'")
            with self.assertRaises(Invalid):
                mqtt_ingest.clock_reply(store, base, 'NODE001')

    def test_clock_rejects_retained_request_and_implausible_server_time(self):
        with tempfile.TemporaryDirectory() as folder:
            store = Store(Path(folder) / 'clock.sqlite3')
            store.seed()
            payload = dict(schema_version=1, node_id='NODE001', request_id='c' * 32 + '-3')
            client = mqtt_ingest.create_client(store)
            wire = Mock()
            with self.assertLogs(level='ERROR'):
                client.on_message(wire, None, Mock(payload=json.dumps(payload).encode(), qos=0,
                    topic='cems/NODE001/time/request', mid=1, retain=True))
            wire.publish.assert_not_called()
            with patch('mqtt_ingest.time.time_ns', return_value=0), self.assertRaises(Invalid):
                mqtt_ingest.clock_reply(store, payload, 'NODE001')

    def test_power_loss_retry_acknowledgment_and_restoration_without_readings(self):
        with tempfile.TemporaryDirectory() as folder:
            store = Store(Path(folder) / 'power.sqlite3')
            store.seed()
            client = mqtt_ingest.create_client(store)
            wire = Mock()
            def deliver(data):
                client.on_message(wire, None, Mock(payload=json.dumps(data).encode(), qos=1,
                                                  topic='cems/NODE001/messages', mid=7))
            outage = dict(message_id='power-open', node_id='NODE001', message_type='alert',
                          alert_id='power-episode', alert_type='POWER_LOSS', severity='CRITICAL',
                          event_time=now(), priority=2, message='Mains power lost (PC817 input confirmed).')
            deliver(outage)
            deliver(outage)
            self.assertEqual(len(store.snapshot()['alert']), 1)
            self.assertEqual(store.snapshot()['power_state'][0]['lost'], 1)
            self.assertEqual(store.snapshot()['latest'], [])
            store.acknowledge('power-episode')
            self.assertEqual(store.snapshot()['power_state'][0]['lost'], 1)
            restored = dict(message_id='power-close', node_id='NODE001', message_type='resolution',
                            alert_id='power-episode', event_time=now(), priority=2)
            deliver(restored)
            deliver(restored)
            deliver(outage)  # Delayed retry must not reopen a restored episode.
            snapshot = store.snapshot()
            self.assertEqual(snapshot['alert'][0]['status'], 'RESOLVED')
            self.assertEqual(snapshot['power_state'][0]['lost'], 0)
            self.assertEqual(snapshot['power_state'][0]['event_time'], restored['event_time'])
            self.assertEqual(len(snapshot['message_delivery']), 2)
            self.assertEqual(snapshot['latest'], [])

    def test_alert_receipts_follow_commit_retry_and_resolution(self):
        with tempfile.TemporaryDirectory() as folder:
            store = Store(Path(folder) / 'alerts.sqlite3')
            store.seed()
            client = mqtt_ingest.create_client(store)
            wire = Mock()
            payload = dict(message_id='A-test-open', node_id='NODE001', message_type='alert',
                           alert_id='A-test', alert_type='HIGH_TEMPERATURE', severity='CRITICAL',
                           event_time=now(), priority=2, message='Both sensors confirm sustained heat.')
            def deliver(data):
                client.on_message(wire, None, Mock(payload=json.dumps(data).encode(), qos=1,
                                                  topic='cems/NODE001/messages', mid=7))
            deliver(payload)
            deliver(payload)  # Lost backend receipt: same immutable event, no duplicate alert.
            snapshot = store.snapshot()
            self.assertEqual(len(snapshot['alert']), 1)
            self.assertEqual(snapshot['alert'][0]['status'], 'ACTIVE')
            self.assertEqual(wire.publish.call_count, 2)
            receipt = json.loads(wire.publish.call_args.args[1])
            self.assertEqual(receipt, {'message_id': 'A-test-open', 'status': 'stored'})
            self.assertEqual(wire.publish.call_args.args[0], 'cems/NODE001/receipts')
            store.acknowledge('A-test')
            deliver(payload)
            self.assertEqual(store.snapshot()['alert'][0]['status'], 'ACKNOWLEDGED')
            resolution = dict(message_id='A-test-close', node_id='NODE001', message_type='resolution',
                              alert_id='A-test', event_time=now(), priority=2)
            deliver(resolution)
            deliver(resolution)
            self.assertEqual(store.snapshot()['alert'][0]['status'], 'RESOLVED')
            wire.reset_mock()
            resolution.update(message_id='bad-close', alert_id='unknown')
            with self.assertLogs(level='ERROR'):
                deliver(resolution)
            wire.publish.assert_not_called()  # Rejected messages must never release the node's journal.

    def test_second_dashboard_cannot_bind_same_port(self):
        first = DashboardServer(('127.0.0.1', 0), BaseHTTPRequestHandler)
        try:
            with self.assertRaises(OSError):
                DashboardServer(first.server_address, BaseHTTPRequestHandler)
        finally:
            first.server_close()

    def test_connection_failure_retries_and_shutdown_disconnects(self):
        stop = Mock()
        stop.is_set.side_effect = [False, False, False, True, True]
        first, second = Mock(), Mock()
        first.connect.side_effect = OSError('broker offline')
        second.loop.return_value = 0
        with patch.object(mqtt_ingest, 'create_client', side_effect=[first, second]), \
                self.assertLogs(level='ERROR'):
            mqtt_ingest.run(stop, Mock())
        first.disconnect.assert_called_once()
        second.connect.assert_called_once()
        second.loop.assert_called_once()
        second.disconnect.assert_called_once()
        stop.wait.assert_called_with(5)

    def test_stopped_worker_does_not_connect(self):
        stop = threading.Event()
        stop.set()
        with patch.object(mqtt_ingest, 'create_client') as factory:
            mqtt_ingest.run(stop, Mock())
        factory.assert_not_called()

    def test_ack_only_after_storage_or_permanent_rejection(self):
        store = Mock()
        client = mqtt_ingest.create_client(store)
        wire = Mock()
        msg = Mock(payload=b'{}', qos=1, topic='cems/NODE001/messages', mid=7)
        client.on_message(wire, None, msg)
        store.ingest.assert_called_with(b'{}', qos=1, expected_node='NODE001')
        wire.ack.assert_called_once_with(7, 1)
        wire.reset_mock()
        store.ingest.side_effect = Invalid('invalid payload')
        with self.assertLogs(level='ERROR'):
            client.on_message(wire, None, msg)
        wire.ack.assert_called_once_with(7, 1)
        wire.reset_mock()
        store.ingest.side_effect = OSError('storage offline')
        with self.assertLogs(level='ERROR'), self.assertRaises(OSError):
            client.on_message(wire, None, msg)
        wire.ack.assert_not_called()
        wire.disconnect.assert_called_once()


if __name__ == '__main__':
    unittest.main()
