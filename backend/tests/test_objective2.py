"""Objective 2 persistence/receipts; temporary DBs and mocked transport only."""
import json
import sqlite3
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from store import Store, Invalid, Conflict, now
from mqtt_ingest import create_client

class Objective2Tests(unittest.TestCase):
 def setUp(self):
  self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup)
  self.store=Store(Path(self.tmp.name)/'test.db');self.store.seed()
  self.client=create_client(self.store);self.wire=Mock()
 def alert(self, **extra):
  return dict(message_id='O2-fire-open',node_id='NODE001',message_type='alert',
   alert_id='O2-fire',alert_type='SMOKE',severity='EMERGENCY',priority=1,
   event_time='2026-01-01T00:00:00Z',message='SIMULATED fire',**extra)
 def deliver(self,p):
  self.client.on_message(self.wire,None,Mock(payload=json.dumps(p).encode(),qos=0,topic='cems/NODE001/messages',mid=3))
 def test_commit_then_receipt_and_lost_receipt_reboot_dedup(self):
  p=self.alert();self.deliver(p)
  self.store=Store(self.store.path);self.client=create_client(self.store)
  for _ in range(10):self.deliver(p)
  data=self.store.snapshot();self.assertEqual(len(data['alert']),1);self.assertEqual(len(data['message_delivery']),1)
  self.assertEqual(self.wire.publish.call_count,11)
  self.assertEqual(data['alert'][0]['event_time'],'2026-01-01T00:00:00.000000Z')
  self.assertGreater(data['alert'][0]['received_at'],data['alert'][0]['event_time'])
 def test_failed_write_has_no_receipt_or_transport_ack(self):
  with patch.object(self.store,'ingest',side_effect=sqlite3.OperationalError('disk full')),self.assertLogs(level='ERROR'):
   with self.assertRaises(sqlite3.OperationalError):self.deliver(self.alert())
  self.wire.publish.assert_not_called();self.wire.ack.assert_not_called();self.wire.disconnect.assert_called_once()
 def test_integrity_write_failure_has_no_receipt(self):
  with patch.object(self.store,'ingest',side_effect=sqlite3.IntegrityError('failed constraint')),self.assertLogs(level='ERROR'):
   with self.assertRaises(sqlite3.IntegrityError):self.deliver(self.alert())
  self.wire.publish.assert_not_called();self.wire.ack.assert_not_called()
 def test_conflicting_id_cannot_release_queue(self):
  p=self.alert();self.deliver(p);self.wire.reset_mock();p['message']='changed'
  with self.assertLogs(level='ERROR'):self.deliver(p)
  self.wire.publish.assert_not_called();self.assertEqual(len(self.store.snapshot()['alert']),1)
 def test_all_durable_routine_types_receive_commit_receipts(self):
  for kind in ('heartbeat','telemetry'):
   p=dict(message_id='O2-'+kind,node_id='NODE001',message_type=kind,priority=3,event_time=now())
   if kind=='telemetry':p.update(sensor_id='N1_TEMP01',sensor_type='temperature',value=24)
   self.deliver(p);self.deliver(p)
   self.assertEqual(json.loads(self.wire.publish.call_args.args[1])['message_id'],p['message_id'])
  self.assertEqual(len(self.store.snapshot()['message_delivery']),2)
 def test_offline_same_sample_new_id_receipted_after_outbox_flush_and_restart(self):
  p=dict(message_id='live-sample',node_id='NODE001',message_type='telemetry',priority=3,
   event_time='2026-01-01T00:00:00Z',sensor_id='N1_TEMP01',sensor_type='temperature',value=24.5)
  self.deliver(p)
  # Influx delivery may already have removed the outbox; dedup must use durable identity.
  with self.store.connect() as db:db.execute('DELETE FROM telemetry_outbox')
  self.store=Store(self.store.path);self.client=create_client(self.store);self.wire.reset_mock()
  p['message_id']='offline-same-sample'
  self.deliver(p);self.deliver(p)
  self.assertEqual(self.wire.publish.call_count,2)
  self.assertEqual(json.loads(self.wire.publish.call_args.args[1])['message_id'],p['message_id'])
  self.wire.disconnect.assert_not_called()
  with self.store.connect() as db:
   self.assertEqual(db.execute('SELECT count(*) FROM telemetry_identity').fetchone()[0],1)
   self.assertEqual(db.execute('SELECT count(*) FROM message_delivery').fetchone()[0],2)
   self.assertEqual(db.execute('SELECT count(*) FROM telemetry_outbox').fetchone()[0],0)
  self.wire.reset_mock();p['value']=25;p['message_id']='conflicting-sample'
  with self.assertLogs(level='ERROR'):self.deliver(p)
  self.wire.publish.assert_not_called();self.wire.ack.assert_called_once();self.wire.disconnect.assert_not_called()
  self.deliver(dict(message_id='after-conflict',node_id='NODE001',message_type='heartbeat',priority=3,event_time=now()))
  self.wire.publish.assert_called_once()
 def test_offline_cold_boot_has_explicit_unknown_time_and_stable_dedup(self):
  p=self.alert(clock_quality='unknown',event_uptime_ms=1200,simulated=True)
  p['alert_type']='POWER_LOSS' # Generic automatic recovery; smoke now requires manual reset.
  self.deliver(p);self.deliver(p)
  row=self.store.snapshot()['alert'][0]
  self.assertEqual(row['clock_quality'],'unknown');self.assertEqual(row['event_uptime_ms'],1200);self.assertEqual(row['simulated'],1)
  self.assertEqual(row['event_time'],row['received_at'])
  # Resolution occurred before upload, after the clock acquired UTC.
  self.deliver(dict(message_id='O2-fire-close',node_id='NODE001',message_type='resolution',priority=1,
   event_time='2026-01-01T01:00:00Z',alert_id='O2-fire'))
  self.assertEqual(self.store.snapshot()['alert'][0]['status'],'RESOLVED')
 def test_unknown_clock_requires_uptime_and_invalid_topic_is_not_receipted(self):
  with self.assertRaises(Invalid):self.store.ingest(json.dumps(self.alert(clock_quality='unknown')))
  p=self.alert();p['node_id']='NODE002'
  with self.assertLogs(level='ERROR'):self.deliver(p)
  self.wire.publish.assert_not_called()
 def test_full_sync_and_migration_are_idempotent(self):
  with self.store.connect() as db:
   self.assertEqual(db.execute('pragma user_version').fetchone()[0],11)
   self.assertEqual(db.execute('pragma synchronous').fetchone()[0],2)
  self.deliver(self.alert());Store(self.store.path)
  self.assertEqual(len(self.store.snapshot()['alert']),1)

if __name__=='__main__':unittest.main()
