"""Two-level API compatibility without changing immutable delivery identities."""
import json
from pathlib import Path
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from store import Store, Conflict, Invalid


class SeverityTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.store = Store(Path(self.tmp.name) / 'test.db')
        self.store.seed()
        self.alert = dict(message_id='legacy-open', node_id='NODE001',
                          message_type='alert', alert_id='legacy', alert_type='SMOKE',
                          severity='EMERGENCY', priority=1, message='Original smoke event',
                          event_time='2026-09-01T00:00:00Z')

    def send(self, payload):
        return self.store.ingest(json.dumps(payload).encode())

    def test_legacy_history_ack_clear_and_immutable_replay(self):
        self.send(self.alert)
        self.assertTrue(self.send({**self.alert, 'replayed': True})['duplicate'])
        with self.assertRaises(Conflict):
            self.send({**self.alert, 'severity': 'CRITICAL'})
        for row in (self.store.snapshot()['alert'][0], self.store.acknowledge('legacy'),
                    self.store.clear_alert('legacy', {'reason': 'Reviewed historical event'}),
                    Store(self.store.path).snapshot()['alert'][0]):
            self.assertEqual(row['severity'], 'CRITICAL')
            self.assertEqual(row['original_severity'], 'EMERGENCY')
            self.assertEqual(row['message'], 'Original smoke event')
            self.assertEqual(row['priority'], 1)
        with self.store.connect() as db:
            self.assertEqual(db.execute('SELECT severity FROM alert').fetchone()[0], 'EMERGENCY')
            self.assertEqual(db.execute('SELECT count(*) FROM message_delivery').fetchone()[0], 1)

    def test_mixed_legacy_evaluation_matches_canonical_alert(self):
        for severity, decision in [('EMERGENCY', 'CRITICAL'), ('CRITICAL', 'EMERGENCY')]:
            suffix = severity
            self.send({**self.alert, 'message_id': suffix, 'alert_id': suffix, 'severity': severity})
            evaluation = dict(message_id='eval-' + suffix, evaluation_id='eval-' + suffix,
                              node_id='NODE001', message_type='alarm_evaluation', priority=2,
                              parameter='smoke', started_at=self.alert['event_time'],
                              decided_at=self.alert['event_time'], event_time=self.alert['event_time'],
                              alert_id=suffix, decision=decision)
            self.send(evaluation)
        rows = self.store.snapshot()['alarm_evaluation']
        self.assertEqual([r['decision'] for r in rows], ['CRITICAL', 'CRITICAL'])
        self.assertEqual(rows[0]['original_decision'], 'EMERGENCY')

    def test_new_levels_and_invalid_level(self):
        for level in ('WARNING', 'CRITICAL'):
            self.send({**self.alert, 'message_id': level, 'alert_id': level, 'severity': level})
        with self.assertRaises(Invalid):
            self.send({**self.alert, 'message_id': 'bad', 'severity': 'DANGER'})
        self.assertEqual({a['severity'] for a in self.store.snapshot()['alert']}, {'WARNING', 'CRITICAL'})

    def test_pending_diagnostics_support_new_and_legacy_firmware(self):
        for severity in ('WARNING', 'NONE'):
            self.send(dict(message_id='pending-' + severity, node_id='NODE001',
                           message_type='heartbeat', event_time=self.alert['event_time'], priority=3,
                           temperature_state=dict(raw_c=28, filtered_c=28, status='PENDING',
                               active=False, fan_on=False, severity=severity, last_alarm_epoch=0)))
