import json
from pathlib import Path
import sqlite3
import sys
import tempfile
import threading
import unittest
import urllib.request
from http.server import ThreadingHTTPServer
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from store import Store, Invalid, Conflict
from sample_data import seed_samples, REFERENCE
from server import handler_for
from influx import Influx


class SampleTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.store = Store(Path(self.temp.name) / 'samples.sqlite3')

    def test_full_fleet_persists_without_resetting_edits_or_device_inventory(self):
        self.store.seed()
        self.assertTrue(seed_samples(self.store)['seeded'])
        snap = self.store.snapshot()
        self.assertEqual(snap['counts']['site'], 242)
        self.assertEqual(snap['counts']['sensor'], 1692)
        self.assertEqual(len(snap['latest']), 1680)
        self.assertEqual(snap['pending_telemetry'], 0)
        self.assertEqual(sum(s['data_source']=='sample' for s in snap['site']), 240)
        self.store.metadata('site', {'site_name':'Edited sample','enabled':0}, 'SAMPLE-SITE-001')
        self.store.save_site_settings('SAMPLE-SITE-001', {'temperature':35,'humidity_low':25,'humidity_high':65})
        self.store.acknowledge('SAMPLE-NODE-001-SMOKE')
        reopened = Store(self.store.path)
        self.assertFalse(seed_samples(reopened)['seeded'])
        with reopened.connect() as db:
            site = db.execute("SELECT * FROM site WHERE site_id='SAMPLE-SITE-001'").fetchone()
            self.assertEqual((site['site_name'],site['enabled']), ('Edited sample',0))
            self.assertEqual(db.execute("SELECT temperature FROM site_settings WHERE site_id='SAMPLE-SITE-001'").fetchone()[0],35)
            self.assertEqual(db.execute("SELECT status FROM alert WHERE alert_id='SAMPLE-NODE-001-SMOKE'").fetchone()[0],'ACKNOWLEDGED')
            self.assertEqual(db.execute('PRAGMA foreign_key_check').fetchall(),[])
            self.assertEqual(db.execute('PRAGMA integrity_check').fetchone()[0],'ok')
            self.assertGreater(db.execute('SELECT count(*) FROM sample_telemetry').fetchone()[0],100000)

    def test_history_ranges_aggregates_and_device_isolation(self):
        self.store.seed()
        seed_samples(self.store, 8)
        sensor = 'SAMPLE-NODE-001-TEMP01'
        raw = self.store.sample_history(sensor, 1, 'raw')
        self.assertEqual((raw['source'],raw['reference_at']), ('sample',REFERENCE))
        self.assertEqual(len(raw['rows']),13)
        self.assertEqual(raw['rows'][0]['_time'],REFERENCE)
        self.assertEqual(raw['rows'][0]['value'],33.5)
        self.assertGreater(len(self.store.sample_history(sensor,24,'raw')['rows']),13)
        for method, seconds in [('60s',60),('300s',300)]:
            row=self.store.sample_history(sensor,1,method)['rows'][0]
            self.assertIsNone(row['value'])
            self.assertEqual(row['avg_value'],33.5)
            self.assertEqual(row['window_seconds'],seconds)
        self.assertEqual(self.store.sample_history('SAMPLE-NODE-001-SMK01',1,'60s')['rows'],[])
        self.assertLess(self.store.sample_history('SAMPLE-NODE-003-TEMP01',1,'raw')['rows'][0]['_time'],REFERENCE)
        self.assertIsNone(self.store.sample_history('N1_TEMP01',24,'raw'))
        with self.assertRaises(Invalid):
            self.store.ingest(json.dumps({'message_id':'overwrite','node_id':'SAMPLE-NODE-001','message_type':'heartbeat','event_time':REFERENCE,'priority':3}).encode())

    def test_conflict_rolls_back_and_invalid_counts_create_nothing(self):
        self.store.metadata('site',{'site_id':'SAMPLE-SITE-002','site_name':'Existing'})
        with self.assertRaises(Conflict):
            seed_samples(self.store,3)
        self.assertEqual(self.store.snapshot()['counts']['site'],1)
        for count in [0,-1,True,1.5,241]:
            with self.assertRaises(Invalid):
                seed_samples(self.store,count)
        with self.store.connect() as db:
            self.assertEqual(db.execute('SELECT count(*) FROM sample_seed').fetchone()[0],0)

    def test_sample_http_history_does_not_require_influx(self):
        seed_samples(self.store,1)
        influx=Influx()
        server=ThreadingHTTPServer(('127.0.0.1',0),handler_for(self.store,influx))
        threading.Thread(target=server.serve_forever,daemon=True).start()
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        with patch.object(influx,'history',side_effect=AssertionError('Sample must stay in SQLite')):
            with urllib.request.urlopen(f'http://127.0.0.1:{server.server_port}/api/history?sensor_id=SAMPLE-NODE-001-TEMP01&hours=24&method=raw') as response:
                result=json.load(response)
                self.assertEqual(result['source'],'sample')
                self.assertGreater(len(result['rows']),13)
