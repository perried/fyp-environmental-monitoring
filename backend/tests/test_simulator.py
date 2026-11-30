"""Exercise the simulator against the real HTTP handler and a temporary database."""
import io
import json
from pathlib import Path
import sys
import tempfile
import threading
import unittest
from http.server import ThreadingHTTPServer
from urllib.error import HTTPError, URLError
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from influx import Influx
from server import handler_for
from store import Store
from simulate_node import Client, SITE, NODE, register, tick, envelope, main


class SimulatorTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.store = Store(Path(self.temp.name) / 'test.sqlite3')
        handler = handler_for(self.store, Influx())
        handler.log_message = lambda *args: None
        self.server = ThreadingHTTPServer(('127.0.0.1', 0), handler)
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()
        self.client = Client(f'http://127.0.0.1:{self.server.server_port}')

    def tearDown(self):
        self.server.shutdown()
        self.server.server_close()
        self.thread.join()
        self.temp.cleanup()

    def test_scenarios_latch_smoke_and_recover_other_conditions(self):
        register(self.client)
        for scenario, kind in [('heat', 'HIGH_TEMPERATURE'), ('humidity', 'HIGH_HUMIDITY'),
                               ('smoke', 'SMOKE'), ('power', 'POWER_LOSS')]:
            tick(self.client, scenario, 0)
            snapshot = self.client.request('/api/snapshot')
            active = [a for a in snapshot['alert'] if a['status'] != 'RESOLVED']
            expected={kind}|({'SMOKE'} if scenario=='power' else set())
            self.assertEqual({a['alert_type'] for a in active}, expected)
            self.store.acknowledge(next(a['alert_id'] for a in active if a['alert_type']==kind))
            # Restart/re-register while a hazard remains; do not duplicate acknowledged alerts.
            register(self.client)
            tick(self.client, scenario, 1)
            self.assertEqual(len([a for a in self.store.snapshot()['alert'] if a['status'] != 'RESOLVED']), len(expected))
            tick(self.client, 'normal', 2)
            self.assertTrue(all(a['status'] != 'RESOLVED' if a['alert_type']=='SMOKE' else a['status']=='RESOLVED' for a in self.store.snapshot()['alert']))
        snapshot = Store(self.store.path).snapshot()
        self.assertEqual(len(snapshot['latest']), 7)
        self.assertEqual(snapshot['pending_telemetry'], 84)
        self.assertEqual(snapshot['counts']['message_delivery'], 91)
        self.assertEqual(snapshot['counts']['site'], 1)
        self.assertTrue(all(r['node_id'] == NODE for r in snapshot['latest']))

    def test_saved_settings_preserved_and_used(self):
        register(self.client)
        self.store.save_site_settings(SITE, {'temperature': 20, 'humidity_low': 50, 'humidity_high': 80})
        register(self.client)
        tick(self.client, 'normal', 0)
        self.assertEqual({a['alert_type'] for a in self.store.snapshot()['alert']},
                         {'HIGH_TEMPERATURE', 'LOW_HUMIDITY'})

    def test_collision_and_disabled_inventory_do_not_get_adopted(self):
        self.store.metadata('site', {'site_id': SITE, 'site_name': 'Real equipment'})
        with self.assertRaisesRegex(RuntimeError, 'conflicts'):
            register(self.client)
        self.assertEqual(self.store.snapshot()['counts']['node'], 0)

    def test_disabled_sensor_stops_registration(self):
        register(self.client)
        self.store.metadata('sensor', {'enabled': 0}, NODE + '-TEMP01')
        with self.assertRaisesRegex(RuntimeError, 'disabled'):
            register(self.client)

    def test_cli_one_batch_and_invalid_payload(self):
        with patch('sys.stdout', new=io.StringIO()):
            self.assertEqual(main(['--url', self.client.url, '--count', '1', '--scenario', 'normal']), 0)
        before = self.store.snapshot()['counts']['message_delivery']
        with self.assertRaisesRegex(RuntimeError, 'HTTP 400'):
            self.client.request('/api/ingest', envelope('telemetry', sensor_id=NODE+'-HUM01',
                                sensor_type='humidity', value=101))
        self.assertEqual(self.store.snapshot()['counts']['message_delivery'], before)

    def test_uncertain_commit_retries_identical_message(self):
        register(self.client)
        message = envelope('telemetry', sensor_id=NODE+'-TEMP01', sensor_type='temperature', value=25)
        sent = []
        def lose_response(request, timeout):
            sent.append(request.data)
            result = self.store.ingest(request.data)
            if len(sent) == 1:
                raise URLError('response lost after commit')
            return io.BytesIO(json.dumps(result).encode())
        with patch('simulate_node.urlopen', side_effect=lose_response), patch('simulate_node.time.sleep'):
            self.assertTrue(self.client.request('/api/ingest', message)['duplicate'])
        self.assertEqual(sent[0], sent[1])
        self.assertEqual(self.store.snapshot()['counts']['message_delivery'], 1)

    def test_unavailable_server_and_permanent_errors(self):
        with patch('simulate_node.urlopen', side_effect=URLError('offline')) as request, patch('simulate_node.time.sleep'):
            with self.assertRaisesRegex(RuntimeError, 'Start backend/server.py'):
                self.client.request('/api/ingest', envelope('heartbeat'))
            self.assertEqual(request.call_count, 3)
        error = HTTPError(self.client.url, 409, 'Conflict', {}, io.BytesIO(b'conflict'))
        with patch('simulate_node.urlopen', side_effect=error) as request:
            with self.assertRaisesRegex(RuntimeError, '409'):
                self.client.request('/api/ingest', envelope('heartbeat'))
            self.assertEqual(request.call_count, 1)


if __name__ == '__main__':
    unittest.main()
