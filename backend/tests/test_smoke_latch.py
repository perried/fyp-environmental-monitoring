"""Manual smoke reset is device-confirmed; silence cannot clear the event."""
import json
from pathlib import Path
import sys
import tempfile
import unittest
from datetime import datetime, timezone
from unittest.mock import Mock
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from store import Store, Invalid, now
from mqtt_ingest import create_client


class SmokeLatchTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup)
        self.store=Store(Path(self.tmp.name)/'test.db');self.store.seed()
        self.alert=dict(message_id='smoke-open',node_id='NODE001',message_type='alert',
                        alert_id='smoke-1',alert_type='SMOKE',severity='CRITICAL',priority=1,
                        event_time='2026-01-01T00:00:00Z',message='Validated gas/smoke')
        self.send(self.alert)

    def send(self,payload):
        return self.store.ingest(json.dumps(payload).encode())

    def status(self):
        return self.store.snapshot()['alert'][0]['status']

    def request(self):
        result=self.store.clear_alert('smoke-1',{'reason':'Inspected room; detector is clear'})
        self.assertTrue(result['clear_pending']);self.assertEqual(self.status(),'ACTIVE')
        return self.store.snapshot()['smoke_reset'][0]

    def ack(self,request,**extra):
        return dict(schema_version=1,node_id='NODE001',revision=request['revision'],
                    alert_id='smoke-1',status='applied',event_time=now(),error='',**extra)

    def test_automatic_resolution_acknowledged_but_alarm_stays_latched(self):
        close=dict(message_id='auto-close',node_id='NODE001',message_type='resolution',
                   priority=1,event_time=now(),alert_id='smoke-1')
        self.send(close);self.assertEqual(self.status(),'ACTIVE')
        self.assertTrue(self.send(close)['duplicate'])
        self.store.acknowledge('smoke-1');self.assertEqual(self.status(),'ACKNOWLEDGED')

    def test_silence_is_five_minutes_and_does_not_clear_alert(self):
        control=self.store.control_actuator('NODE001','buzzer',{'mode':'OFF'})
        requested=datetime.fromisoformat(control['requested_at']).timestamp()
        self.assertEqual(control['expires_at']-int(requested),300)
        self.assertEqual(self.status(),'ACTIVE')
        self.assertEqual(Store(self.store.path).snapshot()['actuator_control'][0]['mode'],'OFF')

    def test_device_confirmation_clears_event_and_cancels_buzzer_override(self):
        self.store.control_actuator('NODE001','buzzer',{'mode':'ON'})
        request=self.request();payload=self.ack(request)
        self.assertTrue(self.store.smoke_reset_ack(payload,'NODE001'))
        row=self.store.snapshot()['alert'][0]
        self.assertEqual(row['status'],'RESOLVED');self.assertEqual(row['resolution_source'],'manual')
        self.assertEqual(row['clearance_reason'],'Inspected room; detector is clear')
        control=self.store.snapshot()['actuator_control'][0]
        self.assertEqual((control['mode'],control['expires_at']),('AUTO',0))
        revision=control['revision'];self.store.smoke_reset_ack(payload,'NODE001')
        self.assertEqual(self.store.snapshot()['actuator_control'][0]['revision'],revision)
        self.assertEqual(self.store.smoke_reset_messages(),[])

    def test_manual_resolution_is_durable_before_reset_ack(self):
        request=self.request()
        self.send(dict(message_id='manual-close',node_id='NODE001',message_type='resolution',
                       priority=1,event_time=now(),alert_id='smoke-1',manual_reset=True))
        self.assertEqual(self.status(),'RESOLVED')
        self.store.smoke_reset_ack(self.ack(request),'NODE001')
        with self.store.connect() as db:
            self.assertEqual(db.execute('SELECT count(*) FROM alert_clearance').fetchone()[0],1)

    def test_unrequested_manual_marker_cannot_clear_smoke(self):
        self.send(dict(message_id='unrequested',node_id='NODE001',message_type='resolution',
                       priority=1,event_time=now(),alert_id='smoke-1',manual_reset=True))
        self.assertEqual(self.status(),'ACTIVE')

    def test_unsafe_rejection_stops_retry_and_retains_alert_until_new_manual_request(self):
        request=self.request();payload=self.ack(request)
        payload.update(status='rejected',error='smoke_not_clear')
        self.store.smoke_reset_ack(payload,'NODE001');self.assertEqual(self.status(),'ACTIVE')
        self.assertEqual(self.store.smoke_reset_messages(),[])
        fresh=self.request();self.assertEqual(fresh['revision'],request['revision']+1)
        self.assertEqual(len(self.store.smoke_reset_messages()),1)
        self.store.smoke_reset_ack(self.ack(request),'NODE001');self.assertEqual(self.status(),'ACTIVE')

    def test_identity_and_confirmation_time_are_checked(self):
        request=self.request()
        with self.assertRaises(Invalid):self.store.smoke_reset_ack(self.ack(request),'NODE002')
        payload=self.ack(request);payload['event_time']='2026-01-01T00:00:00Z'
        with self.assertRaises(Invalid):self.store.smoke_reset_ack(payload,'NODE001')
        self.assertEqual(self.status(),'ACTIVE')

    def test_mqtt_confirmation_clears_matching_retained_reset_command(self):
        request=self.request();client=create_client(self.store);wire=Mock()
        client.on_message(wire,None,Mock(topic='cems/NODE001/smoke/reset/ack',
                          payload=json.dumps(self.ack(request)).encode(),mid=1,qos=1))
        wire.publish.assert_called_once_with('cems/NODE001/smoke/reset/set',b'',qos=1,retain=True)
        self.assertEqual(self.status(),'RESOLVED')
