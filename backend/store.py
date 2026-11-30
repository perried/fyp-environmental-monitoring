"""SQLite metadata and durable, idempotent ingestion for the CEMS prototype."""
import hashlib
import json
import math
import os
from pathlib import Path
import re
import sqlite3
from contextlib import contextmanager
from datetime import datetime, timezone, timedelta

ROOT = Path(__file__).resolve().parent
CLOCK_SKEW_SECONDS = 2
DEFAULT_LIMITS = {'temperature': 27.0, 'humidity_low': 40.0, 'humidity_high': 55.0}
UNITS = {'temperature': '°C', 'humidity': '%RH', 'smoke': 'status',
         'power': 'status', 'current': 'A', 'battery_voltage': 'V'}
TABLES = ('site', 'node', 'sensor', 'threshold_rule', 'alert', 'actuator_event',
          'link_event', 'message_delivery', 'alarm_evaluation')
EDITABLE = {
 'site': {'site_id', 'site_name', 'location', 'description', 'enabled', 'region'},
 'node': {'node_id', 'site_id', 'node_name', 'firmware_version', 'installed_at', 'enabled'},
 'sensor': {'sensor_id', 'node_id', 'sensor_type', 'model', 'unit', 'validation_group', 'enabled'},
 'threshold_rule': {'node_id', 'parameter', 'warning_threshold', 'critical_threshold', 'lower_threshold', 'sustain_seconds', 'enabled'},
}


class Invalid(ValueError):
    pass


class Conflict(Invalid):
    pass


def now():
    return datetime.now(timezone.utc).isoformat(timespec='microseconds').replace('+00:00', 'Z')


def timestamp(value):
    try:
        dt = datetime.fromisoformat(value.replace('Z', '+00:00'))
        if dt.tzinfo is None:
            raise ValueError()
        return dt.astimezone(timezone.utc).isoformat(timespec='microseconds').replace('+00:00', 'Z')
    except (ValueError, AttributeError, TypeError):
        raise Invalid('Timestamps must be ISO 8601 with an explicit timezone.') from None


def identifier(value):
    if not isinstance(value, str) or not re.fullmatch(r'[A-Za-z0-9_-]{1,80}', value):
        raise Invalid('Identifiers require 1–80 letters, digits, underscores or hyphens.')
    return value


def number(value, field):
    if type(value) not in (int, float) or not math.isfinite(value):
        raise Invalid(f'{field} must be a finite number.')
    return value


def integer(value, field, low, high=2147483647):
    if type(value) is not int or not low <= value <= high:
        raise Invalid(f'{field} must be an integer from {low} to {high}.')
    return value


def boolean(value, field):
    if type(value) is bool:
        return int(value)
    return integer(value, field, 0, 1)


def insert(db, table, data):
    keys = list(data)
    return db.execute(f'INSERT INTO {table} ({",".join(keys)}) VALUES ({",".join("?" for _ in keys)})', [data[k] for k in keys])


def canonical_severity(value):
    return 'CRITICAL' if value == 'EMERGENCY' else value


def public_record(row):
    # Preserve SQLite evidence and immutable replay identities; normalize API views.
    record = dict(row)
    for field in ('severity', 'decision'):
        if record.get(field) == 'EMERGENCY':
            record['original_' + field] = record[field]
            record[field] = canonical_severity(record[field])
    return record


class Store:
    def __init__(self, path=None):
        self.path = Path(path or os.getenv('CEMS_DB', str(ROOT / 'data/cems.sqlite3')))
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with self.connect() as db:
            db.execute('PRAGMA journal_mode=WAL')
            version = db.execute('PRAGMA user_version').fetchone()[0]
            if version > 11:
                raise RuntimeError('Database is newer than this application.')
            if version == 0:
                db.executescript('BEGIN IMMEDIATE;\n' + (ROOT / 'migrations/001_initial.sql').read_text(encoding='utf-8') + '\nPRAGMA user_version=1;\nCOMMIT;')
            if version < 2:
                db.executescript('BEGIN IMMEDIATE;\n' + (ROOT / 'migrations/002_dashboard_settings.sql').read_text(encoding='utf-8') + '\nPRAGMA user_version=2;\nCOMMIT;')
            if version < 3:
                db.executescript('BEGIN IMMEDIATE;\n' + (ROOT / 'migrations/003_sample_data.sql').read_text(encoding='utf-8') + '\nPRAGMA user_version=3;\nCOMMIT;')
            if version < 4:
                # Rebuild CHECK constraints without changing dependent foreign keys.
                db.execute('PRAGMA foreign_keys=OFF')
                try:
                    db.executescript('BEGIN IMMEDIATE;\n' + (ROOT / 'migrations/004_clock_skew.sql').read_text(encoding='utf-8'))
                    if db.execute('PRAGMA foreign_key_check').fetchone():
                        raise RuntimeError('Clock-skew migration failed foreign-key validation.')
                    db.execute('PRAGMA user_version=4')
                    db.commit()
                except Exception:
                    db.rollback()
                    raise
                finally:
                    db.execute('PRAGMA foreign_keys=ON')
            if version < 5:
                db.executescript('BEGIN IMMEDIATE;\n' + (ROOT / 'migrations/005_single_sensor_rooms.sql').read_text(encoding='utf-8') + '\nPRAGMA user_version=5;\nCOMMIT;')
            if version < 6:
                db.executescript('BEGIN IMMEDIATE;\n' + (ROOT / 'migrations/006_node_configuration.sql').read_text(encoding='utf-8') + '\nPRAGMA user_version=6;\nCOMMIT;')
                for row in db.execute('SELECT n.node_id,s.* FROM node n JOIN site_settings s USING(site_id)').fetchall():
                    self.queue_node_configuration(db, row['node_id'], row)
            if version < 7:
                db.executescript('BEGIN IMMEDIATE;\n' + (ROOT / 'migrations/007_alert_clearance.sql').read_text(encoding='utf-8') + '\nPRAGMA user_version=7;\nCOMMIT;')
            if version < 8:
                db.executescript('BEGIN IMMEDIATE;\n' + (ROOT / 'migrations/008_actuator_control.sql').read_text(encoding='utf-8') + '\nPRAGMA user_version=8;\nCOMMIT;')

            if version < 9:
                db.executescript('BEGIN IMMEDIATE;\n' + (ROOT / 'migrations/009_temperature_state.sql').read_text(encoding='utf-8') + '\nPRAGMA user_version=9;\nCOMMIT;')

            if version < 10:
                db.executescript('BEGIN IMMEDIATE;\n' + (ROOT / 'migrations/010_store_forward.sql').read_text(encoding='utf-8') + '\nPRAGMA user_version=10;\nCOMMIT;')

        if version < 11:
            with self.connect() as db:
                db.executescript('BEGIN IMMEDIATE;\n' + (ROOT / 'migrations/011_smoke_reset.sql').read_text(encoding='utf-8') + '\nPRAGMA user_version=11;\nCOMMIT;')

    @contextmanager
    def connect(self):
        db = sqlite3.connect(self.path, timeout=15)
        db.row_factory = sqlite3.Row
        db.execute('PRAGMA foreign_keys=ON')
        db.execute('PRAGMA synchronous=FULL')
        try:
            with db:
                yield db
        finally:
            db.close()

    def metadata(self, table, data, key=None):
        if table not in EDITABLE or not isinstance(data, dict) or not data or set(data) - EDITABLE[table]:
            raise Invalid('Unsupported metadata fields.')
        data = dict(data)
        for field, value in data.items():
            if field.endswith('_id'):
                identifier(value)
            elif field == 'enabled':
                data[field] = boolean(value, field)
            elif field == 'sustain_seconds':
                integer(value, field, 0)
            elif field.endswith('_threshold'):
                if value is not None:
                    number(value, field)
            elif field == 'installed_at':
                data[field] = timestamp(value) if value else None
            elif value is not None and (not isinstance(value, str) or not value.strip() or len(value) > 1000):
                raise Invalid(f'{field} must be nonempty text (maximum 1000 characters).')
        if table == 'sensor' and 'sensor_type' in data:
            if data['sensor_type'] not in UNITS:
                raise Invalid('Unsupported sensor type.')
            if 'unit' in data and data['unit'] != UNITS[data['sensor_type']]:
                raise Invalid('Sensor unit does not match its type.')
            data['unit'] = UNITS[data['sensor_type']]
        if table == 'threshold_rule' and data.get('parameter') not in (*UNITS, None):
            raise Invalid('Unsupported parameter.')
        with self.connect() as db:
            pk = db.execute(f'PRAGMA table_info({table})').fetchone()['name']
            if key is None:
                if table == 'site':
                    data['created_at'] = now()
                result = insert(db, table, data)
                key = data.get(pk, result.lastrowid)
                if table == 'site':
                    db.execute('INSERT INTO site_settings VALUES (?,?,?,?,?)', (key, *DEFAULT_LIMITS.values(), now()))
                if table == 'node':
                    settings = db.execute('SELECT * FROM site_settings WHERE site_id=?', (data['site_id'],)).fetchone()
                    if settings:
                        self.apply_node_limits(db, key, settings)
            else:
                # Identities/ownership cannot be reassigned after deployment.
                if any(k.endswith('_id') or k in ('sensor_type', 'unit', 'parameter') for k in data):
                    raise Invalid('Identity, ownership and measurement types are immutable.')
                result = db.execute(f'UPDATE {table} SET '+','.join(f'{k}=?' for k in data)+f' WHERE {pk}=?', [*data.values(), key])
                if not result.rowcount:
                    raise Invalid('Record not found.')
            return dict(db.execute(f'SELECT * FROM {table} WHERE {pk}=?', (key,)).fetchone())

    def snapshot(self):
        with self.connect() as db:
            result = {t: [dict(r) for r in db.execute(f'SELECT * FROM {t} ORDER BY rowid DESC LIMIT 500')] for t in TABLES}
            for t in ('site', 'node', 'sensor', 'threshold_rule'):
                result[t] = [dict(r) for r in db.execute(f'SELECT * FROM {t} ORDER BY rowid DESC')]
            result['alert'] = [dict(r) for r in db.execute("""SELECT a.*,c.reason AS clearance_reason,c.cleared_at,c.device_resolved_at,
                CASE WHEN c.alert_id IS NOT NULL THEN 'manual' WHEN a.status='RESOLVED' THEN 'device' ELSE NULL END AS resolution_source
                FROM alert a LEFT JOIN alert_clearance c USING(alert_id)
                WHERE a.status!='RESOLVED' OR a.alert_id IN (SELECT alert_id FROM alert WHERE status='RESOLVED' ORDER BY resolved_at DESC LIMIT 500)""")]
            result['site_settings'] = [dict(r) for r in db.execute('SELECT * FROM site_settings')]
            result['node_configuration'] = [dict(r) for r in db.execute('SELECT node_id,revision,applied_revision,applied_at,last_error FROM node_configuration')]
            result['temperature_state'] = [dict(r) for r in db.execute('SELECT * FROM temperature_state t WHERE message_id=(SELECT message_id FROM temperature_state WHERE node_id=t.node_id ORDER BY event_time DESC,rowid DESC LIMIT 1)')]
            result['smoke_reset'] = [dict(r) for r in db.execute('SELECT * FROM smoke_reset')]
            result['actuator_control'] = [dict(r) for r in db.execute('SELECT * FROM actuator_control')]
            result['latest_link'] = [dict(r) for r in db.execute('SELECT * FROM link_event e WHERE event_id=(SELECT event_id FROM link_event WHERE node_id=e.node_id ORDER BY event_time DESC,event_id DESC LIMIT 1)')]
            # Event state is independent of telemetry and the resolved-history limit.
            result['power_state'] = [dict(r) for r in db.execute("""
                SELECT a.node_id,a.alert_id,a.status,
                       CASE WHEN c.alert_id IS NOT NULL THEN CASE WHEN c.device_resolved_at IS NULL THEN 1 ELSE 0 END
                            WHEN a.status='RESOLVED' THEN 0 ELSE 1 END AS lost,
                       CASE WHEN c.alert_id IS NOT NULL THEN COALESCE(c.device_resolved_at,a.event_time)
                            ELSE COALESCE(a.resolved_at,a.event_time) END AS event_time
                FROM alert a LEFT JOIN alert_clearance c USING(alert_id) WHERE a.alert_type='POWER_LOSS' AND a.alert_id=(
                    SELECT alert_id FROM alert WHERE node_id=a.node_id AND alert_type='POWER_LOSS'
                    ORDER BY event_time DESC,alert_id DESC LIMIT 1)
            """)]
            result['counts'] = {t: db.execute(f'SELECT COUNT(*) FROM {t}').fetchone()[0] for t in TABLES}
            result['latest'] = [dict(r) for r in db.execute('SELECT l.*,s.node_id,s.sensor_type,s.unit FROM latest_reading l JOIN sensor s USING(sensor_id)')]
            result['pending_telemetry'] = db.execute('SELECT count(*) FROM telemetry_outbox').fetchone()[0]
            result['bandwidth'] = [dict(r) for r in db.execute('SELECT node_id,aggregation_method,count(*) messages,sum(payload_bytes) payload_bytes FROM message_delivery GROUP BY node_id,aggregation_method')]
            result['server_time'] = now()
            result['clock_skew_tolerance_seconds'] = CLOCK_SKEW_SECONDS
            result['stale_seconds'] = int(os.getenv('STALE_SECONDS', '180'))
            result['node_offline_seconds'] = int(os.getenv('NODE_OFFLINE_SECONDS', '15'))
            for table in ('alert', 'alarm_evaluation'):
                result[table] = [public_record(row) for row in result[table]]
            return result

    @staticmethod
    def queue_node_configuration(db, node_id, settings):
        if not db.execute("SELECT 1 FROM node n JOIN site s USING(site_id) WHERE node_id=? AND s.data_source='device'", (node_id,)).fetchone():
            return
        row = db.execute('SELECT revision,desired FROM node_configuration WHERE node_id=?', (node_id,)).fetchone()
        limits = {k: settings[k] for k in DEFAULT_LIMITS}
        if row and json.loads(row['desired']) == limits:
            return
        revision = row['revision'] + 1 if row else 1
        integer(revision, 'revision', 1)
        db.execute('INSERT INTO node_configuration(node_id,revision,desired) VALUES (?,?,?) ON CONFLICT(node_id) DO UPDATE SET revision=excluded.revision,desired=excluded.desired,last_error=NULL', (node_id, revision, json.dumps(limits)))

    def configuration_messages(self):
        with self.connect() as db:
            rows = db.execute("SELECT c.* FROM node_configuration c JOIN node n USING(node_id) JOIN site s USING(site_id) WHERE n.enabled=1 AND s.enabled=1 AND s.data_source='device'").fetchall()
            return [{'schema_version': 1, 'node_id': r['node_id'], 'revision': r['revision'], **json.loads(r['desired'])} for r in rows]

    def configuration_ack(self, payload, expected_node):
        if not isinstance(payload, dict) or type(payload.get('schema_version')) is not int or payload.get('schema_version') != 1 or payload.get('node_id') != expected_node:
            raise Invalid('Invalid configuration acknowledgment identity/version.')
        revision = integer(payload.get('revision'), 'revision', 1)
        if payload.get('status') not in ('applied', 'rejected'):
            raise Invalid('Unsupported configuration status.')
        with self.connect() as db:
            db.execute('BEGIN IMMEDIATE')
            row = db.execute('SELECT * FROM node_configuration WHERE node_id=?', (expected_node,)).fetchone()
            if not row or revision != row['revision']:
                return  # Delayed acknowledgments cannot mark newer desired settings applied.
            if payload['status'] == 'applied':
                desired = json.loads(row['desired'])
                if any(type(payload.get(k)) not in (int, float) or not math.isclose(payload[k], v, rel_tol=0, abs_tol=0.0001) for k, v in desired.items()):
                    raise Invalid('Applied thresholds do not match desired configuration.')
                db.execute('UPDATE node_configuration SET applied_revision=?,applied_at=?,last_error=NULL WHERE node_id=?', (revision, now(), expected_node))
            else:
                error = str(payload.get('error', 'Device rejected configuration'))[:200]
                next_revision = self.rejection_revision(revision, error)
                db.execute('UPDATE node_configuration SET revision=?,last_error=? WHERE node_id=?', (next_revision, error, expected_node))

    @staticmethod
    def rejection_revision(revision, error):
        # A restored database or reused device can lag behind persisted NVS.
        # Old firmware reports only the rejected revision, so advance one step
        # per matching rejection; duplicate/delayed reports are ignored above.
        if error in ('stale_revision', 'revision_conflict') and revision < 2147483647:
            return revision + 1
        return revision

    def control_actuator(self, node_id, actuator, data):
        identifier(node_id)
        if actuator not in ('fan', 'buzzer') or not isinstance(data, dict) or set(data) != {'mode'} or data['mode'] not in ('AUTO','ON','OFF'):
            raise Invalid('Choose fan or buzzer and mode AUTO, ON or OFF.')
        requested_at = now()
        expires_at = 0 if data['mode'] == 'AUTO' else int(datetime.fromisoformat(requested_at.replace('Z','+00:00')).timestamp()) + 300
        with self.connect() as db:
            db.execute('BEGIN IMMEDIATE')
            if not db.execute("SELECT 1 FROM node n JOIN site s USING(site_id) WHERE n.node_id=? AND n.enabled=1 AND s.enabled=1 AND s.data_source='device'", (node_id,)).fetchone():
                raise Invalid('An enabled device node at an enabled site is required.')
            row = db.execute('SELECT revision FROM actuator_control WHERE node_id=? AND actuator=?', (node_id,actuator)).fetchone()
            revision = integer(row['revision'] + 1 if row else 1, 'revision', 1)
            db.execute('''INSERT INTO actuator_control(node_id,actuator,revision,mode,expires_at,requested_at) VALUES(?,?,?,?,?,?)
                ON CONFLICT(node_id,actuator) DO UPDATE SET revision=excluded.revision,mode=excluded.mode,
                expires_at=excluded.expires_at,requested_at=excluded.requested_at,last_error=NULL''',
                (node_id,actuator,revision,data['mode'],expires_at,requested_at))
            return dict(db.execute('SELECT * FROM actuator_control WHERE node_id=? AND actuator=?', (node_id,actuator)).fetchone())

    def actuator_messages(self):
        with self.connect() as db:
            return [dict(schema_version=1, **dict(r)) for r in db.execute("""SELECT c.node_id,c.actuator,c.revision,c.mode,c.expires_at
                FROM actuator_control c JOIN node n USING(node_id) JOIN site s USING(site_id)
                WHERE n.enabled=1 AND s.enabled=1 AND s.data_source='device'""")]

    def actuator_ack(self, payload, expected_node, actuator):
        if not isinstance(payload, dict) or type(payload.get('schema_version')) is not int or payload['schema_version'] != 1 or payload.get('node_id') != expected_node or actuator not in ('fan','buzzer') or payload.get('actuator') != actuator:
            raise Invalid('Invalid actuator acknowledgment identity/version.')
        revision = integer(payload.get('revision'), 'revision', 1)
        if payload.get('status') not in ('applied','rejected'):
            raise Invalid('Unsupported actuator acknowledgment status.')
        with self.connect() as db:
            db.execute('BEGIN IMMEDIATE')
            row = db.execute('SELECT * FROM actuator_control WHERE node_id=? AND actuator=?', (expected_node,actuator)).fetchone()
            if not row or revision != row['revision']:
                return
            if payload['status'] == 'rejected':
                error = str(payload.get('error','Device rejected command'))[:200]
                next_revision = self.rejection_revision(revision, error)
                db.execute('UPDATE actuator_control SET revision=?,last_error=?,reported_at=? WHERE node_id=? AND actuator=?',
                           (next_revision,error,now(),expected_node,actuator))
                return
            if payload.get('mode') != row['mode'] or type(payload.get('expires_at')) is not int or payload['expires_at'] != row['expires_at'] or type(payload.get('output_on')) is not bool or payload.get('effective_mode') not in ('AUTO','ON','OFF') or payload.get('override_reason') not in ('','expired','sensor_fault','smoke_alarm','clock_unavailable','temperature_safety','manual_override','smoke_silenced'):
                raise Invalid('Actuator acknowledgment does not match the command or output contract.')
            reported_at = now()
            observed_at = timestamp(payload.get('event_time'))
            if datetime.fromisoformat(observed_at.replace('Z','+00:00')) > datetime.fromisoformat(reported_at.replace('Z','+00:00')) + timedelta(seconds=CLOCK_SKEW_SECONDS):
                raise Invalid('Actuator event time is ahead of the server clock.')
            if row['applied_revision'] == revision and row['observed_at'] and observed_at < row['observed_at']:
                return
            if row['applied_revision'] != revision or row['output_on'] != int(payload['output_on']) or row['effective_mode'] != payload['effective_mode'] or row['override_reason'] != payload['override_reason']:
                event_id = 'ACT-' + hashlib.sha256(f'{expected_node}:{actuator}:{revision}:{reported_at}'.encode()).hexdigest()[:40]
                insert(db, 'actuator_event', dict(event_id=event_id,node_id=expected_node,actuator_type=actuator,
                    action='ON' if payload['output_on'] else 'OFF',event_time=observed_at,
                    reason=f"Node-confirmed output; requested {row['mode']}, effective {payload['effective_mode']}, revision {revision}; {payload['override_reason'] or 'no interlock'}"))
            db.execute('''UPDATE actuator_control SET applied_revision=?,reported_at=?,observed_at=?,output_on=?,effective_mode=?,override_reason=?,last_error=NULL
                WHERE node_id=? AND actuator=?''', (revision,reported_at,observed_at,int(payload['output_on']),payload['effective_mode'],payload['override_reason'],expected_node,actuator))

    @staticmethod
    def apply_node_limits(db, node_id, settings):
        for parameter, warning, critical, lower in [('temperature', None, settings['temperature'], None), ('humidity', settings['humidity_high'], None, settings['humidity_low'])]:
            db.execute('INSERT INTO threshold_rule(node_id,parameter,warning_threshold,critical_threshold,lower_threshold,sustain_seconds,enabled) VALUES(?,?,?,?,?,60,1) ON CONFLICT(node_id,parameter) DO UPDATE SET warning_threshold=excluded.warning_threshold,critical_threshold=excluded.critical_threshold,lower_threshold=excluded.lower_threshold,sustain_seconds=60,enabled=1', (node_id, parameter, warning, critical, lower))
        Store.queue_node_configuration(db, node_id, settings)

    def save_site_settings(self, site_id, values):
        identifier(site_id)
        if not isinstance(values, dict) or set(values) != {'temperature','humidity_low','humidity_high'}:
            raise Invalid('Provide temperature, humidity_low and humidity_high.')
        for field, value in values.items():
            number(value, field)
        if not -40 <= values['temperature'] <= 80 or not 0 <= values['humidity_low'] < values['humidity_high'] <= 100:
            raise Invalid('Use -40 to 80 °C and a humidity range from 0 to 100% with low below high.')
        with self.connect() as db:
            db.execute('BEGIN IMMEDIATE')
            if not db.execute('SELECT 1 FROM site WHERE site_id=?', (site_id,)).fetchone():
                raise Invalid('Site not found.')
            db.execute('INSERT INTO site_settings VALUES(?,?,?,?,?) ON CONFLICT(site_id) DO UPDATE SET temperature=excluded.temperature,humidity_low=excluded.humidity_low,humidity_high=excluded.humidity_high,updated_at=excluded.updated_at', (site_id, values['temperature'], values['humidity_low'], values['humidity_high'], now()))
            for node in db.execute('SELECT node_id FROM node WHERE site_id=?', (site_id,)).fetchall():
                self.apply_node_limits(db, node['node_id'], values)
            return dict(db.execute('SELECT * FROM site_settings WHERE site_id=?', (site_id,)).fetchone())

    @staticmethod
    def finish_smoke_reset(db, request, observed):
        row = db.execute('SELECT * FROM alert WHERE alert_id=?', (request['alert_id'],)).fetchone()
        if not row or row['alert_type'] != 'SMOKE':
            raise Invalid('Smoke reset target is unavailable.')
        observed = max(observed, row['event_time'])
        if row['status'] != 'RESOLVED':
            db.execute('INSERT OR IGNORE INTO alert_clearance(alert_id,reason,cleared_at,device_resolved_at) VALUES(?,?,?,?)',
                       (request['alert_id'],request['reason'],now(),observed))
            db.execute("UPDATE alert SET status='RESOLVED',resolved_at=? WHERE alert_id=?", (observed,request['alert_id']))
            control = db.execute("SELECT revision FROM actuator_control WHERE node_id=? AND actuator='buzzer'", (row['node_id'],)).fetchone()
            revision = integer(control['revision']+1 if control else 1, 'revision', 1)
            db.execute("""INSERT INTO actuator_control(node_id,actuator,revision,mode,expires_at,requested_at)
                VALUES(?,'buzzer',?,'AUTO',0,?) ON CONFLICT(node_id,actuator) DO UPDATE SET
                revision=excluded.revision,mode='AUTO',expires_at=0,requested_at=excluded.requested_at,last_error=NULL""",
                (row['node_id'],revision,now()))

    def smoke_reset_messages(self):
        with self.connect() as db:
            return [dict(schema_version=1, **dict(r)) for r in db.execute("""SELECT r.node_id,r.revision,r.alert_id,r.expires_at
                FROM smoke_reset r JOIN node n USING(node_id) JOIN site s USING(site_id)
                WHERE n.enabled=1 AND s.enabled=1 AND s.data_source='device' AND r.last_error IS NULL
                AND (r.applied_revision IS NULL OR r.applied_revision!=r.revision)
                AND r.expires_at>CAST(strftime('%s','now') AS INTEGER)""")]

    def smoke_reset_ack(self, payload, expected_node):
        if not isinstance(payload, dict) or type(payload.get('schema_version')) is not int or payload['schema_version'] != 1 or payload.get('node_id') != expected_node:
            raise Invalid('Invalid smoke-reset acknowledgment identity/version.')
        revision = integer(payload.get('revision'), 'revision', 1)
        alert_id = identifier(payload.get('alert_id'))
        if payload.get('status') not in ('applied','rejected'):
            raise Invalid('Invalid smoke-reset status.')
        with self.connect() as db:
            db.execute('BEGIN IMMEDIATE')
            request = db.execute('SELECT * FROM smoke_reset WHERE node_id=?', (expected_node,)).fetchone()
            if not request or revision != request['revision'] or alert_id != request['alert_id']:
                return False
            if payload['status'] == 'rejected':
                if request['applied_revision'] == revision:
                    return True
                error = str(payload.get('error','reset_rejected'))[:200]
                next_revision = self.rejection_revision(revision, error)
                db.execute('UPDATE smoke_reset SET revision=?,last_error=?,reported_at=? WHERE node_id=?',
                           (next_revision,None if next_revision!=revision else error,now(),expected_node))
                return True
            observed = timestamp(payload.get('event_time'))
            when = datetime.fromisoformat(observed)
            if when > datetime.now(timezone.utc)+timedelta(seconds=CLOCK_SKEW_SECONDS) or when.timestamp()>request['expires_at']+CLOCK_SKEW_SECONDS or when < datetime.fromisoformat(request['requested_at'])-timedelta(seconds=CLOCK_SKEW_SECONDS):
                raise Invalid('Smoke-reset confirmation time does not match its request.')
            self.finish_smoke_reset(db, request, observed)
            db.execute('UPDATE smoke_reset SET applied_revision=?,reported_at=?,last_error=NULL WHERE node_id=?',
                       (revision,now(),expected_node))
            return True

    def sample_history(self, sensor_id, hours, method):
        with self.connect() as db:
            site = db.execute('SELECT s.* FROM site s JOIN node n USING(site_id) JOIN sensor se USING(node_id) WHERE se.sensor_id=?', (sensor_id,)).fetchone()
            if not site or site['data_source'] != 'sample':
                return None
            start = timestamp((datetime.fromisoformat(site['sample_reference_at'].replace('Z','+00:00'))-timedelta(hours=hours)).isoformat())
            rows = [dict(r) for r in db.execute('SELECT event_time AS _time,value,min_value,max_value,avg_value,sample_count,window_seconds FROM sample_telemetry WHERE sensor_id=? AND aggregation_method=? AND event_time>=? AND event_time<=? ORDER BY event_time DESC LIMIT 1000', (sensor_id,method,start,site['sample_reference_at']))]
            return {'rows':rows,'source':'sample','reference_at':site['sample_reference_at']}

    def acknowledge(self, alert_id):
        with self.connect() as db:
            row = db.execute('SELECT * FROM alert WHERE alert_id=?', (alert_id,)).fetchone()
            if not row:
                raise Invalid('Alert not found.')
            if row['status'] == 'ACTIVE':
                db.execute("UPDATE alert SET status='ACKNOWLEDGED',acknowledged_at=? WHERE alert_id=?", (now(), alert_id))
            return public_record(db.execute('SELECT * FROM alert WHERE alert_id=?', (alert_id,)).fetchone())

    def clear_alert(self, alert_id, data):
        if not isinstance(data, dict) or not isinstance(data.get('reason'), str) or not 3 <= len(data['reason'].strip()) <= 500:
            raise Invalid('A reason of 3–500 characters is required.')
        with self.connect() as db:
            db.execute('BEGIN IMMEDIATE')
            row = db.execute('SELECT * FROM alert WHERE alert_id=?', (alert_id,)).fetchone()
            if not row:
                raise Invalid('Alert not found.')
            if row['status'] != 'RESOLVED' and row['alert_type'] == 'SMOKE':
                enabled = db.execute("SELECT 1 FROM node n JOIN site s USING(site_id) WHERE n.node_id=? AND n.enabled=1 AND s.enabled=1 AND s.data_source='device'", (row['node_id'],)).fetchone()
                if not enabled:
                    raise Invalid('Smoke reset requires an enabled physical node.')
                prior = db.execute('SELECT * FROM smoke_reset WHERE node_id=?', (row['node_id'],)).fetchone()
                if prior and prior['alert_id'] == alert_id and not prior['last_error'] and prior['applied_revision'] != prior['revision'] and prior['expires_at'] > int(datetime.now(timezone.utc).timestamp()):
                    return {**public_record(row), 'clear_pending': True}
                revision = integer(prior['revision'] + 1 if prior else 1, 'revision', 1)
                requested = now()
                expires = int(datetime.fromisoformat(requested).timestamp()) + 300
                db.execute('''INSERT INTO smoke_reset(node_id,revision,alert_id,reason,requested_at,expires_at)
                    VALUES(?,?,?,?,?,?) ON CONFLICT(node_id) DO UPDATE SET revision=excluded.revision,
                    alert_id=excluded.alert_id,reason=excluded.reason,requested_at=excluded.requested_at,
                    expires_at=excluded.expires_at,last_error=NULL''',
                    (row['node_id'], revision, alert_id, data['reason'].strip(), requested, expires))
                return {**public_record(row), 'clear_pending': True}
            if row['status'] != 'RESOLVED':
                cleared_at = now()
                db.execute('INSERT INTO alert_clearance(alert_id,reason,cleared_at) VALUES (?,?,?)',
                           (alert_id, data['reason'].strip(), cleared_at))
                db.execute("UPDATE alert SET status='RESOLVED',resolved_at=? WHERE alert_id=?",
                           (max(cleared_at, row['event_time']), alert_id))
            return public_record(db.execute('SELECT a.*,c.reason AS clearance_reason,c.cleared_at FROM alert a LEFT JOIN alert_clearance c USING(alert_id) WHERE a.alert_id=?', (alert_id,)).fetchone())

    def ingest(self, raw, qos=0, expected_node=None):
        if len(raw) > 65536:
            raise Invalid('Payload exceeds 64 KiB.')
        try:
            p = json.loads(raw)
        except (ValueError, UnicodeDecodeError):
            raise Invalid('Invalid JSON.') from None
        if not isinstance(p, dict):
            raise Invalid('A JSON object is required.')
        try:
            message_id, node_id = identifier(p['message_id']), identifier(p['node_id'])
            if expected_node is not None and node_id != expected_node:
                raise Invalid('MQTT topic and node_id disagree.')
            kind = p['message_type']
            received = now()
            clock_quality = p.get('clock_quality', 'utc')
            if clock_quality not in ('utc', 'unknown'):
                raise Invalid('clock_quality must be utc or unknown.')
            uptime = p.get('event_uptime_ms')
            if uptime is not None:
                integer(uptime, 'event_uptime_ms', 0, 4294967295)
            if clock_quality == 'unknown' and uptime is None:
                raise Invalid('Unknown UTC requires event_uptime_ms.')
            # UTC cannot be reconstructed across a cold offline boot. Preserve this
            # uncertainty explicitly; receipt time is only a database ordering fallback.
            event_time = received if clock_quality == 'unknown' else timestamp(p['event_time'])
            transport = dict(clock_quality=clock_quality, event_uptime_ms=uptime,
                             simulated=boolean(p.get('simulated', False), 'simulated'))
            ahead = (datetime.fromisoformat(event_time) - datetime.fromisoformat(received)).total_seconds()
            if ahead > CLOCK_SKEW_SECONDS:
                raise Invalid('event_time is more than 2 seconds ahead; synchronize the node clock.')
            clock_skew_ms = math.ceil(max(0, ahead) * 1000)
            priority = integer(p['priority'], 'priority', 1, 3)
            integer(qos, 'qos', 0, 2)
            replayed = boolean(p.get('replayed', False), 'replayed')
            method = p.get('aggregation_method', 'raw')
            if method not in ('raw', '60s', '300s'):
                raise Invalid('aggregation_method must be raw, 60s or 300s.')
            identity = {k: v for k, v in p.items() if k != 'replayed'}
            digest = hashlib.sha256(json.dumps(identity, sort_keys=True, allow_nan=False).encode()).hexdigest()
            with self.connect() as db:
                db.execute('BEGIN IMMEDIATE')
                previous = db.execute('SELECT payload_hash FROM message_delivery WHERE message_id=?', (message_id,)).fetchone()
                if previous:
                    if previous[0] != digest:
                        raise Conflict('message_id already belongs to a different payload.')
                    return {'message_id': message_id, 'duplicate': True}
                node = db.execute("SELECT n.* FROM node n JOIN site s USING(site_id) WHERE node_id=? AND n.enabled=1 AND s.enabled=1 AND s.data_source='device'", (node_id,)).fetchone()
                if not node:
                    raise Invalid('Unknown, sample-only or deactivated node/site. Device messages require a device site.')
                base = {'node_id': node_id, 'event_time': event_time}
                telemetry_duplicate = False
                if kind == 'telemetry':
                    sensor = db.execute('SELECT * FROM sensor WHERE sensor_id=? AND node_id=? AND enabled=1', (identifier(p['sensor_id']), node_id)).fetchone()
                    if not sensor or sensor['sensor_type'] != p['sensor_type']:
                        raise Invalid('Sensor is disabled, unknown or does not match this node/type.')
                    if method == 'raw':
                        value = number(p['value'], 'value')
                        fields = {'value': value, 'sample_count': 1, 'window_seconds': 0}
                    else:
                        fields = {f'{k}_value': number(p[k], k) for k in ('min', 'max', 'avg')}
                        if not fields['min_value'] <= fields['avg_value'] <= fields['max_value']:
                            raise Invalid('Aggregate must satisfy min <= avg <= max.')
                        fields.update(sample_count=integer(p['sample_count'], 'sample_count', 1), window_seconds=int(method[:-1]))
                        value = fields['avg_value']
                    values = [v for k, v in fields.items() if k in ('value', 'min_value', 'max_value', 'avg_value')]
                    if sensor['sensor_type'] == 'humidity' and any(not 0 <= v <= 100 for v in values):
                        raise Invalid('Humidity must be 0–100 %RH.')
                    if sensor['sensor_type'] in ('smoke', 'power') and (method != 'raw' or value not in (0, 1)):
                        raise Invalid('Status sensors require raw 0/1 values.')
                    tags = {'site_id': node['site_id'], 'node_id': node_id, 'sensor_id': sensor['sensor_id'], 'sensor_type': sensor['sensor_type'], 'aggregation_method': method}
                    line = 'telemetry,' + ','.join(f'{k}={v}' for k, v in tags.items()) + ' '
                    line += ','.join(f'{k}={v}'+('i' if k in ('sample_count','window_seconds') else '') for k, v in fields.items())
                    dt = datetime.fromisoformat(event_time.replace('Z', '+00:00'))
                    epoch = datetime(1970, 1, 1, tzinfo=timezone.utc)
                    delta = dt - epoch
                    line += ' ' + str((delta.days*86400+delta.seconds)*1000000+delta.microseconds)
                    point = db.execute('''SELECT t.message_id,m.payload_hash FROM telemetry_identity t
                        JOIN message_delivery m USING(message_id)
                        WHERE t.sensor_id=? AND t.aggregation_method=? AND t.event_time=?''',
                        (sensor['sensor_id'], method, event_time)).fetchone()
                    if point:
                        # A live sample can also be committed to the offline queue
                        # under a new envelope ID. Compare the entire wire identity
                        # with only that ID replaced; never overwrite a changed point.
                        original_identity = {**identity, 'message_id': point['message_id']}
                        original_digest = hashlib.sha256(json.dumps(original_identity, sort_keys=True, allow_nan=False).encode()).hexdigest()
                        if original_digest != point['payload_hash']:
                            raise Conflict('Sensor/method/event-time already belongs to a different sample.')
                        telemetry_duplicate = True
                elif kind == 'alert':
                    data = {**base, **{k: p[k] for k in ('alert_id', 'alert_type', 'severity', 'message')}, 'priority': priority, 'received_at': received, 'sensor_id': p.get('sensor_id')}
                    identifier(data['alert_id'])
                    if data['sensor_id'] is not None:
                        identifier(data['sensor_id'])
                    if data['severity'] not in ('WARNING','CRITICAL','EMERGENCY'):
                        raise Invalid('Unsupported alert severity.')
                    for field in ('alert_type', 'message'):
                        if not isinstance(data[field], str) or not data[field].strip() or len(data[field]) > 2000:
                            raise Invalid(f'{field} must be nonempty text up to 2000 characters.')
                    data['clock_skew_ms'] = clock_skew_ms
                    data.update(transport)
                    insert(db, 'alert', data)
                elif kind == 'resolution':
                    identifier(p['alert_id'])
                    row = db.execute('SELECT * FROM alert WHERE alert_id=? AND node_id=?', (p['alert_id'], node_id)).fetchone()
                    if row and row['clock_quality'] == 'unknown':
                        event_time = max(event_time, row['event_time'])
                        base['event_time'] = event_time
                    if not row or event_time < row['event_time']:
                        raise Invalid('Resolution must reference an existing earlier alert on this node.')
                    if row['alert_type'] == 'SMOKE':
                        request = db.execute('SELECT * FROM smoke_reset WHERE node_id=? AND alert_id=?', (node_id,p['alert_id'])).fetchone()
                        if p.get('manual_reset') is True and request:
                            self.finish_smoke_reset(db, request, event_time)
                    else:
                        if row['status'] != 'RESOLVED':
                            db.execute("UPDATE alert SET status='RESOLVED',resolved_at=? WHERE alert_id=?", (event_time, p['alert_id']))
                        db.execute('UPDATE alert_clearance SET device_resolved_at=? WHERE alert_id=? AND device_resolved_at IS NULL', (event_time, p['alert_id']))
                elif kind in ('actuator_event', 'link_event', 'alarm_evaluation'):
                    columns = {r['name'] for r in db.execute(f'PRAGMA table_info({kind})')}
                    data = {k: v for k, v in p.items() if k in columns}
                    data['node_id'] = node_id
                    for field in data:
                        if field.endswith('_id') and data[field] is not None:
                            identifier(data[field])
                        if field.endswith('_at') or field == 'event_time':
                            data[field] = timestamp(data[field])
                            if (datetime.fromisoformat(data[field]) - datetime.fromisoformat(received)).total_seconds() > CLOCK_SKEW_SECONDS:
                                raise Invalid('Event timestamps cannot be in the future.')
                        if field in ('primary_value', 'validation_value') and data[field] is not None:
                            number(data[field], field)
                        if field in ('actuator_type','action','reason','details','parameter','decision','event_type') and data[field] is not None:
                            if not isinstance(data[field], str) or not data[field].strip() or len(data[field]) > 2000:
                                raise Invalid(f'{field} must be nonempty text up to 2000 characters.')
                    if kind == 'alarm_evaluation' and data.get('decision') != 'SUPPRESSED':
                        alert = db.execute('SELECT severity FROM alert WHERE alert_id=? AND node_id=?', (data.get('alert_id'), node_id)).fetchone()
                        if not alert or canonical_severity(alert['severity']) != canonical_severity(data.get('decision')):
                            raise Invalid('Confirmed evaluation must match its alert severity.')
                    if kind == 'alarm_evaluation' and data.get('decided_at') != event_time:
                        raise Invalid('Alarm evaluation event_time must equal decided_at.')
                    insert(db, kind, data)
                elif kind == 'heartbeat' and 'temperature_state' in p:
                    t = p['temperature_state']
                    fields = {'raw_c','filtered_c','status','active','fan_on','severity','last_alarm_epoch'}
                    if not isinstance(t, dict) or set(t) != fields:
                        raise Invalid('Invalid temperature_state fields.')
                    for field in ('raw_c', 'filtered_c'):
                        if t[field] is not None and not -40 <= number(t[field], field) <= 80:
                            raise Invalid('Temperature diagnostics must be -40 to 80 C or null.')
                    if type(t['active']) is not bool or type(t['fan_on']) is not bool:
                        raise Invalid('Temperature active and fan_on must be booleans.')
                    if t['status'] not in ('NORMAL','WARMUP','PENDING','ALARM','RECOVERING','SENSOR_FAULT'):
                        raise Invalid('Invalid temperature status.')
                    expected = 'WARNING' if t['status'] == 'RECOVERING' else 'CRITICAL' if t['active'] else 'WARNING' if t['status'] == 'SENSOR_FAULT' else 'NONE'
                    if (t['severity'] not in ((expected, 'WARNING') if t['status'] == 'PENDING' else (expected,)) or
                        (t['status'] in ('ALARM','RECOVERING') and not t['active']) or
                        (t['active'] and t['status'] not in ('ALARM','RECOVERING','SENSOR_FAULT')) or
                        (t['status'] == 'SENSOR_FAULT') != (t['raw_c'] is None) or
                        (t['status'] != 'SENSOR_FAULT' and t['filtered_c'] is None)):
                        raise Invalid('Inconsistent temperature status.')
                    integer(t['last_alarm_epoch'], 'last_alarm_epoch', 0, 4102444800)
                elif kind != 'heartbeat':
                    raise Invalid('Unsupported message_type.')
                insert(db, 'message_delivery', {'message_id': message_id, **base, 'message_type': kind, 'priority': priority, 'qos': qos, 'aggregation_method': method, 'payload_bytes': len(raw), 'received_at': received, 'replayed': replayed, 'payload_hash': digest, 'clock_skew_ms': clock_skew_ms, **transport})
                if kind == 'heartbeat' and 'temperature_state' in p:
                    insert(db, 'temperature_state', {'message_id': message_id, **base, **t})
                if kind == 'telemetry' and not telemetry_duplicate:
                    insert(db, 'telemetry_identity', {'sensor_id': sensor['sensor_id'], 'aggregation_method': method, 'event_time': event_time, 'message_id': message_id})
                    insert(db, 'telemetry_outbox', {'message_id': message_id, 'line': line})
                    db.execute("INSERT INTO latest_reading VALUES (?,?,?,?,?) ON CONFLICT(sensor_id) DO UPDATE SET event_time=excluded.event_time,received_at=excluded.received_at,value=excluded.value,aggregation_method=excluded.aggregation_method WHERE excluded.event_time>latest_reading.event_time OR (excluded.event_time=latest_reading.event_time AND CASE excluded.aggregation_method WHEN 'raw' THEN 0 WHEN '60s' THEN 1 ELSE 2 END < CASE latest_reading.aggregation_method WHEN 'raw' THEN 0 WHEN '60s' THEN 1 ELSE 2 END)", (sensor['sensor_id'], event_time, received, value, method))
                db.execute('UPDATE node SET last_seen=? WHERE node_id=?', (received, node_id))
            return {'message_id': message_id, 'duplicate': False,
                    'telemetry_queued': kind == 'telemetry' and not telemetry_duplicate,
                    'point_duplicate': telemetry_duplicate}
        except KeyError as exc:
            raise Invalid(f'Missing required field: {exc.args[0]}') from None
        except (TypeError, ValueError) as exc:
            if isinstance(exc, Invalid):
                raise
            raise Invalid('Invalid field type or non-finite JSON number.') from None

    def seed(self):
        """Explicit demo inventory only. Never insert fabricated readings or alerts."""
        for n in (1, 2):
            with self.connect() as db:
                if db.execute('SELECT 1 FROM site WHERE site_id=?', (f'SITE00{n}',)).fetchone():
                    continue
                insert(db, 'site', {'site_id': f'SITE00{n}', 'site_name': f'Lab Site {"AB"[n-1]}', 'location': 'MUBAS test environment', 'description': 'Demo inventory; no hardware commissioned.', 'created_at': now()})
                insert(db, 'node', {'node_id': f'NODE00{n}', 'site_id': f'SITE00{n}', 'node_name': f'Site Node {n}'})
                for suffix, kind, model in [('TEMP01','temperature','DHT11'),('HUM01','humidity','DHT11'),('SMK01','smoke','MQ-2'),('PWR01','power',None),('BAT01','battery_voltage',None),('CUR01','current',None)]:
                    insert(db, 'sensor', {'sensor_id': f'N{n}_{suffix}', 'node_id': f'NODE00{n}', 'sensor_type': kind, 'model': model, 'unit': UNITS[kind], 'validation_group': None})
