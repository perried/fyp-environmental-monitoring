import json
from pathlib import Path
import sys
import tempfile
import unittest
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from store import Store, Invalid, Conflict


class TemperatureStateTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.store = Store(Path(self.temp.name) / 'test.sqlite3')
        self.store.seed()
        self.p = dict(message_id='state-1', node_id='NODE001', message_type='heartbeat',
                      event_time='2026-09-01T00:00:00Z', priority=3,
                      temperature_state=dict(raw_c=30, filtered_c=29, status='PENDING',
                          active=False, fan_on=False, severity='NONE', last_alarm_epoch=0))

    def ingest(self):
        return self.store.ingest(json.dumps(self.p).encode())

    def test_history_restart_replay_and_latest_order(self):
        self.ingest()
        self.assertTrue(self.ingest()['duplicate'])
        self.p.update(message_id='older', event_time='2026-08-31T00:00:00Z')
        self.ingest()
        snapshot = Store(self.store.path).snapshot()
        self.assertEqual(snapshot['temperature_state'][0]['status'], 'PENDING')
        self.assertEqual(snapshot['temperature_state'][0]['message_id'], 'state-1')
        with self.store.connect() as db:
            self.assertEqual(db.execute('SELECT count(*) FROM temperature_state').fetchone()[0], 2)
            self.assertEqual(db.execute('PRAGMA foreign_key_check').fetchall(), [])

    def test_fault_retains_alarm_and_raw_null_without_erasing_other_telemetry(self):
        self.p['temperature_state'].update(raw_c=None, filtered_c=None, status='SENSOR_FAULT',
            active=True, fan_on=True, severity='CRITICAL')
        self.ingest()
        r = self.store.snapshot()['temperature_state'][0]
        self.assertIsNone(r['raw_c'])
        self.assertEqual(r['active'], 1)
        self.assertEqual(r['fan_on'], 1)

    def test_invalid_diagnostics_roll_back_entire_delivery(self):
        for changes in [dict(raw_c=81), dict(active='yes'), dict(status='NORMAL',raw_c=None),
                        dict(status='ALARM',active=False),dict(severity='EMERGENCY'),
                        dict(filtered_c=None),dict(last_alarm_epoch=-1)]:
            original = dict(self.p['temperature_state'])
            self.p['temperature_state'].update(changes)
            with self.subTest(changes=changes), self.assertRaises(Invalid):
                self.ingest()
            self.assertEqual(self.store.snapshot()['counts']['message_delivery'], 0)
            self.p['temperature_state'] = original

    def test_legacy_heartbeat_still_accepted_and_conflicts_detected(self):
        self.ingest()
        self.p['temperature_state']['raw_c'] = 31
        with self.assertRaises(Conflict):
            self.ingest()
        self.p.pop('temperature_state')
        self.p['message_id'] = 'legacy-heartbeat'
        self.ingest()


    def test_recovery_warning_keeps_active_cooling_and_legacy_states_valid(self):
        self.p['temperature_state'].update(status='RECOVERING', active=True,
            severity='WARNING', fan_on=True, raw_c=28, filtered_c=28)
        self.ingest()
        row=self.store.snapshot()['temperature_state'][0]
        self.assertEqual((row['status'],row['severity'],row['active'],row['fan_on']),
                         ('RECOVERING','WARNING',1,1))
        for changes in ({'active':False},{'severity':'CRITICAL'},{'raw_c':None}):
            self.p['message_id']='invalid-'+next(iter(changes))
            original=self.p['temperature_state'].copy()
            self.p['temperature_state'].update(changes)
            with self.assertRaises(Invalid):self.ingest()
            self.p['temperature_state']=original
