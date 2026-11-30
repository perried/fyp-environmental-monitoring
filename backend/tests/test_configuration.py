import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import Mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from store import Store, Invalid
from mqtt_ingest import create_client


class ConfigurationTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.store = Store(Path(self.temp.name) / 'config.sqlite3')
        self.store.seed()
        self.limits = dict(temperature=27.0, humidity_low=40.0, humidity_high=55.0)
        self.store.save_site_settings('SITE001', self.limits)

    def ack(self, config, **changes):
        return {**config, 'status': 'applied', **changes}

    def test_configuration_revision_persistence_and_new_node_inheritance(self):
        first = self.store.configuration_messages()[0]
        self.assertEqual(first['revision'], 1)
        self.store.save_site_settings('SITE001', self.limits)
        self.assertEqual(self.store.configuration_messages()[0]['revision'], 1)
        self.store.configuration_ack(self.ack(first), 'NODE001')
        self.store.save_site_settings('SITE001', {**self.limits, 'temperature': 28})
        second = self.store.configuration_messages()[0]
        self.assertEqual(second['revision'], 2)
        self.store.configuration_ack(self.ack(first), 'NODE001')
        row = self.store.snapshot()['node_configuration'][0]
        self.assertNotEqual(row['revision'], row['applied_revision'])
        self.store.metadata('node', dict(node_id='NODE003', site_id='SITE001', node_name='New room node'))
        inherited = next(c for c in Store(self.store.path).configuration_messages() if c['node_id'] == 'NODE003')
        self.assertEqual(inherited['temperature'], 28)

    def test_ack_identity_values_and_disabled_node(self):
        config = self.store.configuration_messages()[0]
        for changes in ({'node_id': 'NODE002'}, {'temperature': 99}, {'temperature': True}, {'revision': True}):
            with self.assertRaises(Invalid):
                self.store.configuration_ack(self.ack(config, **changes), 'NODE001')
        self.assertIsNone(self.store.snapshot()['node_configuration'][0]['applied_revision'])
        self.store.configuration_ack(self.ack(config, status='rejected', error='storage_failed'), 'NODE001')
        self.assertEqual(self.store.snapshot()['node_configuration'][0]['last_error'], 'storage_failed')
        self.store.configuration_ack(self.ack(config), 'NODE001')
        self.assertIsNone(self.store.snapshot()['node_configuration'][0]['last_error'])
        self.store.metadata('node', {'enabled': 0}, 'NODE001')
        self.assertEqual(self.store.configuration_messages(), [])

    def test_mqtt_ack_follows_database_commit(self):
        config = self.store.configuration_messages()[0]
        client, wire = create_client(self.store), Mock()
        message = Mock(payload=json.dumps(self.ack(config)).encode(), qos=1,
                       topic='cems/NODE001/config/ack', mid=42)
        client.on_message(wire, None, message)
        self.assertEqual(self.store.snapshot()['node_configuration'][0]['applied_revision'], 1)
        wire.ack.assert_called_once_with(42, 1)

    def test_recovery_when_device_revision_is_ahead(self):
        for device_revision in range(1, 14):
            config = self.store.configuration_messages()[0]
            error = 'stale_revision' if device_revision < 13 else 'revision_conflict'
            rejected = self.ack(config, status='rejected', error=error)
            self.store.configuration_ack(rejected, 'NODE001')
            self.store.configuration_ack(rejected, 'NODE001')
            # Repeated delivery advances only once and retains desired values.
            pending = Store(self.store.path).configuration_messages()[0]
            self.assertEqual(pending, {**config, 'revision': config['revision'] + 1})
            self.store.configuration_ack(self.ack(config), 'NODE001')
            self.assertIsNone(self.store.snapshot()['node_configuration'][0]['applied_revision'])
        self.store.configuration_ack(self.ack(pending), 'NODE001')
        row = self.store.snapshot()['node_configuration'][0]
        self.assertEqual(row['applied_revision'], 14)
        self.assertIsNone(row['last_error'])

    def test_recovery_does_not_wrap_revision_limit(self):
        with self.store.connect() as db:
            db.execute('UPDATE node_configuration SET revision=2147483647')
        config = self.store.configuration_messages()[0]
        self.store.configuration_ack(self.ack(config, status='rejected', error='revision_conflict'), 'NODE001')
        self.assertEqual(self.store.configuration_messages()[0], config)
        self.assertEqual(self.store.snapshot()['node_configuration'][0]['last_error'], 'revision_conflict')


if __name__ == '__main__':
    unittest.main()
