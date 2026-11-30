import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import Mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from store import Store, Invalid, now
from mqtt_ingest import create_client


class ActuatorTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.store = Store(Path(self.temp.name)/'actuators.sqlite3')
        self.store.seed()

    def ack(self, command, **changes):
        return {**command, 'status':'applied', 'output_on':True, 'effective_mode':'ON', 'override_reason':'', 'event_time':now(), **changes}

    def test_revision_restart_expiry_and_independent_actuators(self):
        first = self.store.control_actuator('NODE001','fan',{'mode':'ON'})
        self.assertGreater(first['expires_at'],0)
        self.assertIsNone(first['applied_revision'])
        self.store.control_actuator('NODE001','buzzer',{'mode':'OFF'})
        commands = Store(self.store.path).actuator_messages()
        self.assertEqual(len(commands),2)
        fan = next(c for c in commands if c['actuator']=='fan')
        self.store.actuator_ack(self.ack(fan),'NODE001','fan')
        self.store.actuator_ack(self.ack(fan),'NODE001','fan')
        self.assertEqual(self.store.snapshot()['counts']['actuator_event'],1)
        self.store.actuator_ack(self.ack(fan,output_on=False,event_time='2020-01-01T00:00:00Z'),'NODE001','fan')
        self.assertEqual(self.store.snapshot()['actuator_control'][0]['output_on'],1)
        with self.assertRaises(Invalid):
            self.store.actuator_ack(self.ack(fan,event_time='2100-01-01T00:00:00Z'),'NODE001','fan')
        self.store.control_actuator('NODE001','fan',{'mode':'AUTO'})
        self.store.actuator_ack(self.ack(fan),'NODE001','fan')
        row = next(r for r in self.store.snapshot()['actuator_control'] if r['actuator']=='fan')
        self.assertEqual(row['revision'],2)
        self.assertEqual(row['expires_at'],0)
        self.assertNotEqual(row['applied_revision'],row['revision'])

    def test_validation_disabled_nodes_and_rejected_or_protected_output(self):
        for actuator,body in [('relay',{'mode':'ON'}),('fan',{}),('fan',{'mode':'bad'}),('fan',None),('fan',{'mode':'ON','expires_at':999})]:
            with self.subTest(actuator=actuator,body=body), self.assertRaises(Invalid):
                self.store.control_actuator('NODE001',actuator,body)
        with self.assertRaises(Invalid):
            self.store.control_actuator('missing','fan',{'mode':'ON'})
        self.store.control_actuator('NODE001','buzzer',{'mode':'OFF'})
        cmd = self.store.actuator_messages()[0]
        for changes in ({'node_id':'NODE002'},{'actuator':'fan'},{'revision':True},{'mode':'ON'},{'output_on':1},{'expires_at':False}):
            with self.subTest(changes=changes), self.assertRaises(Invalid):
                self.store.actuator_ack(self.ack(cmd,**changes),'NODE001','buzzer')
        self.store.actuator_ack(self.ack(cmd,status='rejected',error='storage_failed'),'NODE001','buzzer')
        self.assertEqual(self.store.snapshot()['actuator_control'][0]['last_error'],'storage_failed')
        self.store.actuator_ack(self.ack(cmd,effective_mode='OFF',override_reason='smoke_alarm'),'NODE001','buzzer')
        row = self.store.snapshot()['actuator_control'][0]
        self.assertEqual(row['output_on'],1)
        self.assertEqual(row['override_reason'],'smoke_alarm')
        self.store.actuator_ack(self.ack(cmd,effective_mode='AUTO',override_reason='expired',output_on=False),'NODE001','buzzer')
        self.assertEqual(self.store.snapshot()['counts']['actuator_event'],2)
        self.store.metadata('node',{'enabled':0},'NODE001')
        self.assertEqual(self.store.actuator_messages(),[])
        with self.assertRaises(Invalid):
            self.store.control_actuator('NODE001','fan',{'mode':'AUTO'})

    def test_mqtt_ack_is_committed_before_transport_ack(self):
        self.store.control_actuator('NODE001','fan',{'mode':'ON'})
        cmd = self.store.actuator_messages()[0]
        client,wire = create_client(self.store),Mock()
        def committed(*args):
            self.assertEqual(self.store.snapshot()['actuator_control'][0]['applied_revision'],1)
        wire.ack.side_effect=committed
        client.on_message(wire,None,Mock(payload=json.dumps(self.ack(cmd)).encode(),topic='cems/NODE001/actuators/fan/ack',mid=1,qos=1))
        wire.ack.assert_called_once_with(1,1)

    def test_recovery_preserves_expired_lease_and_independent_actuators(self):
        requested_at = self.store.control_actuator('NODE001','fan',{'mode':'ON'})['requested_at']
        self.store.control_actuator('NODE001','buzzer',{'mode':'AUTO'})
        with self.store.connect() as db:
            db.execute("UPDATE actuator_control SET expires_at=1 WHERE actuator='fan'")
        fan, buzzer = sorted(self.store.actuator_messages(), key=lambda c:c['actuator'], reverse=True)
        for error in ('stale_revision', 'revision_conflict'):
            rejected = self.ack(fan,status='rejected',error=error)
            self.store.actuator_ack(rejected,'NODE001','fan')
            self.store.actuator_ack(rejected,'NODE001','fan')
            commands = Store(self.store.path).actuator_messages()
            pending = next(c for c in commands if c['actuator']=='fan')
            self.assertEqual(pending,{**fan,'revision':fan['revision']+1})
            self.assertIn(buzzer,commands)
            self.store.actuator_ack(self.ack(fan),'NODE001','fan')
            row = next(r for r in self.store.snapshot()['actuator_control'] if r['actuator']=='fan')
            self.assertIsNone(row['applied_revision'])
            self.assertEqual(row['requested_at'], requested_at)
            fan = pending
        self.store.actuator_ack(self.ack(fan,effective_mode='AUTO',override_reason='expired',output_on=False),'NODE001','fan')
        row = next(r for r in self.store.snapshot()['actuator_control'] if r['actuator']=='fan')
        self.assertEqual(row['applied_revision'],3)
        self.assertIsNone(row['last_error'])


if __name__=='__main__':
    unittest.main()
