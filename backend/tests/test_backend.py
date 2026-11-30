import json
from pathlib import Path
import sqlite3
import sys
import tempfile
import threading
import unittest
import urllib.error
import urllib.request
from http.server import ThreadingHTTPServer
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from store import Store, Invalid, Conflict
from influx import Influx
from server import handler_for


class DatabaseTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.store = Store(Path(self.temp.name) / 'test.sqlite3')
        self.store.seed()

    def test_bounded_clock_skew_preserves_timestamps_and_evidence(self):
        receipt = '2026-09-01T00:00:00.000000Z'
        for kind in ('telemetry', 'heartbeat', 'alert'):
            with self.subTest(kind=kind), patch('store.now', return_value=receipt):
                message = self.payload(message_id='skew-' + kind, message_type=kind,
                    event_time='2026-09-01T00:00:00.075000Z', clock_skew_ms=0)
                if kind == 'alert':
                    message.update(alert_id='skew-alert', alert_type='HIGH_TEMPERATURE',
                                   severity='WARNING', message='Test clock skew')
                raw = json.dumps(message).encode()
                self.store.ingest(raw)
                self.assertTrue(self.store.ingest(raw)['duplicate'])
                with self.store.connect() as db:
                    row = db.execute('SELECT * FROM message_delivery WHERE message_id=?',
                                     (message['message_id'],)).fetchone()
                    self.assertEqual(row['clock_skew_ms'], 75)
                    self.assertEqual(row['received_at'], receipt)
                    self.assertEqual(row['event_time'], message['event_time'])
                    if kind == 'alert':
                        self.assertEqual(db.execute('SELECT clock_skew_ms FROM alert WHERE alert_id=?',
                                         ('skew-alert',)).fetchone()[0], 75)
        with patch('store.now', return_value=receipt):
            self.ingest(message_id='boundary', event_time='2026-09-01T00:00:02.000000Z')
            with self.assertRaises(Invalid):
                self.ingest(message_id='too-far', event_time='2026-09-01T00:00:02.000001Z')
        with self.store.connect() as db:
            self.assertIsNone(db.execute("SELECT 1 FROM message_delivery WHERE message_id='too-far'").fetchone())
            self.assertEqual(db.execute('PRAGMA foreign_key_check').fetchall(), [])

    def test_clock_migration_preserves_populated_database(self):
        self.ingest()
        self.alert()
        with self.store.connect() as db:
            # Reconstruct a real version-3 fixture using its original table definitions.
            db.execute('PRAGMA foreign_keys=OFF')
            original = (Path(__file__).resolve().parents[1] / 'migrations/001_initial.sql').read_text()
            for table in ('alert', 'message_delivery'):
                start = original.index('CREATE TABLE ' + table + ' (')
                end = original.index('\n);', start) + 3
                schema = original[start:end].replace('CREATE TABLE ' + table + ' (', 'CREATE TABLE old_' + table + ' (')
                db.execute(schema)
                cols = [r['name'] for r in db.execute('PRAGMA table_info(old_' + table + ')')]
                db.execute('INSERT INTO old_' + table + ' SELECT ' + ','.join(cols) + ' FROM ' + table)
                db.execute('DROP TABLE ' + table)
                db.execute('ALTER TABLE old_' + table + ' RENAME TO ' + table)
            db.execute('PRAGMA user_version=3')
        reopened = Store(self.store.path)
        with reopened.connect() as db:
            self.assertEqual(db.execute('SELECT count(*) FROM message_delivery').fetchone()[0], 2)
            self.assertEqual(db.execute('SELECT count(*) FROM telemetry_outbox').fetchone()[0], 1)
            self.assertEqual(db.execute('SELECT count(*) FROM alert').fetchone()[0], 1)
            self.assertEqual(db.execute('PRAGMA foreign_key_check').fetchall(), [])
            self.assertEqual(db.execute('SELECT sum(clock_skew_ms) FROM message_delivery').fetchone()[0], 0)

    def payload(self, **changes):
        return {'message_id':'M1','node_id':'NODE001','message_type':'telemetry','sensor_id':'N1_TEMP01','sensor_type':'temperature','event_time':'2026-09-01T00:00:00Z','priority':3,'value':24.5,**changes}

    def ingest(self, **changes):
        return self.store.ingest(json.dumps(self.payload(**changes)).encode())

    def alert(self, **changes):
        p = {'message_id':'MA','node_id':'NODE001','message_type':'alert','alert_id':'A1','alert_type':'HIGH_TEMPERATURE','severity':'CRITICAL','priority':2,'message':'Test hazard','event_time':'2026-09-01T00:00:00Z',**changes}
        return self.store.ingest(json.dumps(p).encode())

    def test_migration_seed_and_restart(self):
        self.store.seed()
        reopened = Store(self.store.path)
        snap = reopened.snapshot()
        self.assertEqual(snap['counts']['site'], 2)
        self.assertEqual(snap['counts']['sensor'], 12)
        self.assertEqual(snap['latest'], [])
        with reopened.connect() as db:
            self.assertEqual(db.execute('PRAGMA foreign_key_check').fetchall(), [])

    def test_relationships_and_history_deletion_restricted(self):
        with self.assertRaises(sqlite3.IntegrityError):
            self.store.metadata('node', {'node_id':'N3','node_name':'Missing site','site_id':'missing'})
        with self.assertRaises(sqlite3.IntegrityError), self.store.connect() as db:
            db.execute("DELETE FROM site WHERE site_id='SITE001'")
        self.store.metadata('site', {'enabled':0}, 'SITE001')
        with self.assertRaises(Invalid):
            self.ingest()

    def test_metadata_validation(self):
        for change in ({'sustain_seconds':-1},{'sustain_seconds':1.5},{'warning_threshold':float('inf')}):
            with self.assertRaises(Invalid):
                self.store.metadata('threshold_rule', {'node_id':'NODE001','parameter':'temperature','sustain_seconds':60,**change})
        with self.assertRaises(Invalid):
            self.store.metadata('sensor', {'sensor_id':'X','node_id':'NODE001','sensor_type':'humidity','unit':'V'})
        with self.assertRaises(Invalid):
            self.store.metadata('node', {'site_id':'SITE002'}, 'NODE001')

    def test_site_settings_survive_restart_and_apply_to_new_nodes(self):
        settings = {'temperature':32.0,'humidity_low':30.0,'humidity_high':60.0}
        self.store.save_site_settings('SITE001', settings)
        self.store.metadata('site', {'region':'Southern'}, 'SITE001')
        self.store.metadata('node', {'node_id':'NODE003','site_id':'SITE001','node_name':'Another node'})
        snapshot = Store(self.store.path).snapshot()
        self.assertEqual(snapshot['site_settings'][0]['temperature'],32)
        rules = [r for r in snapshot['threshold_rule'] if r['node_id']=='NODE003']
        self.assertEqual(len(rules),2)
        self.assertEqual(next(r for r in rules if r['parameter']=='humidity')['lower_threshold'],30)
        self.assertEqual(next(s for s in snapshot['site'] if s['site_id']=='SITE001')['region'],'Southern')
        with self.assertRaises(Invalid):
            self.store.save_site_settings('SITE001', {**settings,'humidity_low':90})
        self.assertEqual(self.store.snapshot()['site_settings'][0]['humidity_low'],30)

    def test_version_one_migration_preserves_inventory_and_alerts(self):
        path = Path(self.temp.name)/'old.sqlite3'
        with sqlite3.connect(path) as db:
            db.executescript((Path(__file__).resolve().parents[1]/'migrations/001_initial.sql').read_text(encoding='utf-8'))
            db.execute("INSERT INTO site(site_id,site_name,created_at) VALUES('EXISTING','Existing site','2026-01-01T00:00:00.000000Z')")
            db.execute('PRAGMA user_version=1')
        db.close()
        updated=Store(path)
        self.assertEqual(updated.snapshot()['site'][0]['site_id'],'EXISTING')
        with updated.connect() as db:
            self.assertEqual(db.execute('PRAGMA user_version').fetchone()[0],11)

    def test_single_sensor_migration_retires_channels_preserving_history(self):
        for n in (1, 2):
            for suffix, kind in [('TEMP02','temperature'),('HUM02','humidity'),('SMK02','smoke')]:
                self.store.metadata('sensor', {'sensor_id':f'N{n}_{suffix}', 'node_id':f'NODE00{n}',
                    'sensor_type':kind, 'validation_group':'TEMP_ROOM'})
        self.store.ingest(json.dumps(self.payload(sensor_id='N1_TEMP02')).encode())
        self.alert(sensor_id='N1_TEMP02')
        with self.store.connect() as db:
            for table in ('alert', 'message_delivery'):
                for column in ('clock_quality', 'event_uptime_ms', 'simulated'):
                    db.execute(f'ALTER TABLE {table} DROP COLUMN {column}')
            db.execute('PRAGMA user_version=4')
        migrated=Store(self.store.path)
        snap=migrated.snapshot()
        retired=[s for s in snap['sensor'] if s['sensor_id'].endswith('02')]
        self.assertEqual(len(retired),6)
        self.assertTrue(all(not s['enabled'] for s in retired))
        self.assertTrue(any(r['sensor_id']=='N1_TEMP02' for r in snap['latest']))
        self.assertEqual(snap['alert'][0]['status'],'ACTIVE')
        self.assertTrue(all(s['validation_group'] is None for s in snap['sensor']))
        with self.assertRaises(Invalid):
            migrated.ingest(json.dumps(self.payload(message_id='retired',sensor_id='N1_TEMP02')).encode())
        self.assertEqual(Store(self.store.path).snapshot()['counts']['sensor'],18)

    def test_unresolved_alerts_are_not_lost_behind_history_limit(self):
        self.alert()
        with self.store.connect() as db:
            for i in range(510):
                db.execute("INSERT INTO alert(alert_id,node_id,alert_type,severity,priority,message,event_time,received_at,status,resolved_at) VALUES(?,'NODE001','SMOKE','EMERGENCY',1,'Resolved test','2026-01-01T00:00:00.000000Z','2026-01-01T00:00:01.000000Z','RESOLVED','2026-01-01T00:00:02.000000Z')", (f'past-{i}',))
        self.assertIn('A1', [a['alert_id'] for a in self.store.snapshot()['alert']])
        self.assertEqual(len(self.store.snapshot()['alert']),501)

    def test_telemetry_delivery_and_duplicate(self):
        p=json.dumps(self.payload()).encode()
        self.store.ingest(p, qos=2)
        self.assertTrue(self.ingest(replayed=True)['duplicate'])
        snap=self.store.snapshot()
        self.assertEqual(snap['message_delivery'][0]['payload_bytes'], len(p))
        self.assertEqual(snap['message_delivery'][0]['qos'], 2)
        self.assertEqual(snap['pending_telemetry'], 1)
        with self.assertRaises(Conflict):
            self.ingest(value=30)
        alias = self.ingest(message_id='same-point')
        self.assertTrue(alias['point_duplicate'])
        self.assertFalse(alias['telemetry_queued'])
        with self.assertRaises(Conflict):
            self.ingest(message_id='changed-point', value=30)
        self.assertEqual(self.store.snapshot()['counts']['message_delivery'],2)
        self.assertEqual(self.store.snapshot()['pending_telemetry'],1)

    def test_replay_does_not_replace_newer_observation(self):
        self.ingest()
        self.ingest(message_id='older',event_time='2026-08-01T00:00:00Z',replayed=True,value=40)
        self.assertEqual(self.store.snapshot()['latest'][0]['value'],24.5)
        self.assertEqual(self.store.snapshot()['message_delivery'][0]['replayed'],1)

    def test_invalid_payloads_roll_back(self):
        for changes in ({'priority':0},{'value':True},{'value':'24'},{'value':float('nan')},{'event_time':'2026-09-01'}, {'event_time':'2099-01-01T00:00:00Z'},{'sensor_id':'N2_TEMP01'},{'sensor_type':'humidity'},{'node_id':'missing'},{'aggregation_method':'10s'}, {'replayed':'false'}):
            with self.subTest(changes=changes), self.assertRaises(Invalid):
                self.ingest(**changes)
        for raw in (b'[]',b'{',b'null'):
            with self.assertRaises(Invalid):
                self.store.ingest(raw)
        self.assertEqual(self.store.snapshot()['counts']['message_delivery'],0)

    def test_aggregate_validation_and_line_protocol(self):
        with self.assertRaises(Invalid):
            self.ingest(aggregation_method='60s',min=30,avg=25,max=40,sample_count=12)
        with self.assertRaises(Invalid):
            self.ingest(aggregation_method='60s',min=20,avg=25,max=30,sample_count=0)
        self.ingest(aggregation_method='60s',min=20,avg=25,max=30,sample_count=12)
        with self.store.connect() as db:
            line=db.execute('SELECT line FROM telemetry_outbox').fetchone()[0]
        self.assertIn('window_seconds=60i',line)
        self.assertIn('sample_count=12i',line)
        self.assertIn('avg_value=25',line)

    def test_alert_ack_resolution_and_sensor_ownership(self):
        with self.assertRaises(sqlite3.IntegrityError):
            self.alert(sensor_id='N2_TEMP01')
        self.alert()
        self.store.acknowledge('A1')
        self.assertEqual(Store(self.store.path).snapshot()['alert'][0]['status'],'ACKNOWLEDGED')
        self.store.ingest(json.dumps({'message_id':'resolve','node_id':'NODE001','message_type':'resolution','alert_id':'A1','priority':2,'event_time':'2026-09-01T00:01:00Z'}).encode())
        self.assertEqual(self.store.acknowledge('A1')['status'],'RESOLVED')

    def test_manual_clear_preserves_history_and_survives_restart_and_replay(self):
        self.alert()
        self.store.acknowledge('A1')
        closed = self.store.clear_alert('A1', {'reason':'Checked readings after reconnect'})
        self.assertEqual(closed['status'], 'RESOLVED')
        self.assertIsNotNone(closed['acknowledged_at'])
        self.assertEqual(self.store.clear_alert('A1', {'reason':'Repeated click'})['clearance_reason'], closed['clearance_reason'])
        self.assertTrue(self.alert()['duplicate'])
        row = Store(self.store.path).snapshot()['alert'][0]
        self.assertEqual(row['resolution_source'], 'manual')
        self.assertEqual(row['clearance_reason'], closed['clearance_reason'])
        self.store.ingest(json.dumps({'message_id':'later-recovery','node_id':'NODE001','message_type':'resolution','alert_id':'A1','priority':2,'event_time':'2026-09-01T00:01:00Z'}).encode())
        row = self.store.snapshot()['alert'][0]
        self.assertEqual(row['resolved_at'], closed['resolved_at'])
        self.assertIsNotNone(row['device_resolved_at'])
        self.alert(message_id='MA2', alert_id='A2')
        self.assertEqual(sum(a['status']!='RESOLVED' for a in self.store.snapshot()['alert']), 1)
        with self.store.connect() as db:
            self.assertEqual(db.execute('PRAGMA foreign_key_check').fetchall(), [])

    def test_manual_clear_validation_and_device_recovery_provenance(self):
        self.alert()
        for body in ({}, None, [], {'reason':None}, {'reason':'  '}, {'reason':'a'*501}):
            with self.subTest(body=body), self.assertRaises(Invalid):
                self.store.clear_alert('A1', body)
        with self.assertRaises(Invalid):
            self.store.clear_alert('missing', {'reason':'Checked readings'})
        self.assertEqual(self.store.snapshot()['alert'][0]['status'], 'ACTIVE')
        self.store.ingest(json.dumps({'message_id':'recovery','node_id':'NODE001','message_type':'resolution','alert_id':'A1','priority':2,'event_time':'2026-09-01T00:01:00Z'}).encode())
        self.store.clear_alert('A1', {'reason':'Late click'})
        row = self.store.snapshot()['alert'][0]
        self.assertEqual(row['resolution_source'], 'device')
        self.assertIsNone(row['clearance_reason'])

    def test_manual_clear_does_not_fabricate_power_restoration(self):
        self.alert(alert_type='POWER_LOSS')
        self.store.clear_alert('A1', {'reason':'Operator checked old alert'})
        self.assertEqual(self.store.snapshot()['power_state'][0]['lost'], 1)
        self.store.ingest(json.dumps({'message_id':'power-recovery','node_id':'NODE001','message_type':'resolution','alert_id':'A1','priority':1,'event_time':'2026-09-01T00:01:00Z'}).encode())
        self.assertEqual(self.store.snapshot()['power_state'][0]['lost'], 0)

    def test_evaluation_integrity_and_link_actuator(self):
        self.alert()
        base={'message_id':'E1','node_id':'NODE001','message_type':'alarm_evaluation','priority':2,'event_time':'2026-09-01T00:01:00Z','evaluation_id':'E1','parameter':'temperature','started_at':'2026-09-01T00:00:00Z','decided_at':'2026-09-01T00:01:00Z','decision':'CRITICAL','alert_id':'A1'}
        self.store.ingest(json.dumps(base).encode())
        with self.assertRaises(sqlite3.IntegrityError):
            self.store.ingest(json.dumps({**base,'message_id':'E2','evaluation_id':'E2','decision':'SUPPRESSED'}).encode())
        for kind, extras in [('link_event',{'event_type':'LINK_RESTORED'}),('actuator_event',{'actuator_type':'fan','action':'ON','trigger_alert_id':'A1'})]:
            self.store.ingest(json.dumps({'message_id':kind,'node_id':'NODE001','message_type':kind,'event_id':kind,'priority':2,'event_time':'2026-09-01T00:01:00Z',**extras}).encode())
        self.assertEqual(self.store.snapshot()['counts']['actuator_event'],1)

    def test_outbox_failure_and_retry(self):
        self.ingest()
        influx=Influx()
        with patch.object(influx,'request',side_effect=ConnectionError('offline')):
            self.assertEqual(influx.flush(self.store),0)
        self.assertEqual(self.store.snapshot()['pending_telemetry'],1)
        with patch.object(influx,'request',return_value=b'') as request:
            self.assertEqual(influx.flush(self.store),1)
            self.assertIn('precision=us',request.call_args.args[0])
        self.assertEqual(self.store.snapshot()['pending_telemetry'],0)
        self.assertEqual(self.store.snapshot()['counts']['message_delivery'],1)

    def test_history_adapter(self):
        influx=Influx()
        with patch.object(influx,'request',return_value=b',result,table,_time,value\n,_result,0,2026-09-01T00:00:00Z,24.5\n'):
            self.assertEqual(influx.history('N1_TEMP01',24,'raw')[0]['value'],'24.5')

    def test_mqtt_topic_identity(self):
        with self.assertRaises(Invalid):
            self.store.ingest(json.dumps(self.payload()).encode(),expected_node='NODE002')

    def test_http_routes_and_errors(self):
        influx=Influx()
        server=ThreadingHTTPServer(('127.0.0.1',0),handler_for(self.store,influx))
        threading.Thread(target=server.serve_forever,daemon=True).start()
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        root=f'http://127.0.0.1:{server.server_port}'
        with urllib.request.urlopen(root+'/') as response:
            page = response.read()
            self.assertIn(b'id="overview-page"',page)
            self.assertRegex(page, rb'src="app\.js(?:\?[^"\s]*)?"')
            self.assertNotIn(b'Database workspace',page)
        with urllib.request.urlopen(root+'/api/snapshot') as response:
            self.assertEqual(json.load(response)['counts']['site'],2)
        with urllib.request.urlopen(root+'/database.html') as response:
            self.assertTrue(response.url.endswith('/index.html'))
        with urllib.request.urlopen(root+'/frontend/?sample=1') as response:
            self.assertTrue(response.url.endswith('/index.html?sample=1'))
        settings=urllib.request.Request(root+'/api/sites/SITE001/settings',data=b'{"temperature":32,"humidity_low":30,"humidity_high":60}',headers={'Content-Type':'application/json'})
        with urllib.request.urlopen(settings) as response:
            self.assertEqual(json.load(response)['temperature'],32)
        self.alert()
        clear=urllib.request.Request(root+'/api/alerts/A1/clear',data=b'{"reason":"Verified after reconnect"}',headers={'Content-Type':'application/json'})
        with urllib.request.urlopen(clear) as response:
            self.assertEqual(json.load(response)['status'],'RESOLVED')
        invalid_clear=urllib.request.Request(root+'/api/alerts/A1/clear',data=b'{}',headers={'Content-Type':'application/json'})
        with self.assertRaises(urllib.error.HTTPError) as error:
            urllib.request.urlopen(invalid_clear)
        self.assertEqual(error.exception.code,400)
        error.exception.close()
        control=urllib.request.Request(root+'/api/nodes/NODE001/actuators/fan',data=b'{"mode":"ON"}',headers={'Content-Type':'application/json'})
        with urllib.request.urlopen(control) as response:
            command=json.load(response)
            self.assertEqual(command['mode'],'ON')
            self.assertIsNone(command['applied_revision'])
        request=urllib.request.Request(root+'/api/ingest',data=json.dumps(self.payload()).encode(),headers={'Content-Type':'application/json'})
        with urllib.request.urlopen(request) as response:
            self.assertEqual(response.status,202)
        bad=urllib.request.Request(root+'/api/records/site',data=b'{"site_id":"NEW","site_name":"New site"}',headers={'Content-Type':'application/json','Origin':'https://foreign.example'})
        with self.assertRaises(urllib.error.HTTPError) as error:
            urllib.request.urlopen(bad)
        self.assertEqual(error.exception.code,403)
        error.exception.close()
        with self.assertRaises(urllib.error.HTTPError) as error:
            urllib.request.urlopen(root+'/api/history?sensor_id=N1_TEMP01&hours=2')
        self.assertEqual(error.exception.code,400)
        error.exception.close()


if __name__=='__main__':
    unittest.main()
