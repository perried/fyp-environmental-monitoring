CREATE TABLE site (
 site_id TEXT PRIMARY KEY NOT NULL, site_name TEXT NOT NULL UNIQUE,
 location TEXT, description TEXT, created_at TEXT NOT NULL,
 enabled INTEGER NOT NULL DEFAULT 1 CHECK(enabled IN (0,1))
);
CREATE TABLE node (
 node_id TEXT PRIMARY KEY NOT NULL, site_id TEXT NOT NULL REFERENCES site(site_id),
 node_name TEXT NOT NULL, firmware_version TEXT, installed_at TEXT, last_seen TEXT,
 enabled INTEGER NOT NULL DEFAULT 1 CHECK(enabled IN (0,1))
);
CREATE TABLE sensor (
 sensor_id TEXT PRIMARY KEY NOT NULL, node_id TEXT NOT NULL REFERENCES node(node_id),
 sensor_type TEXT NOT NULL, model TEXT, unit TEXT, validation_group TEXT,
 enabled INTEGER NOT NULL DEFAULT 1 CHECK(enabled IN (0,1)), UNIQUE(sensor_id,node_id)
);
CREATE TABLE threshold_rule (
 rule_id INTEGER PRIMARY KEY, node_id TEXT NOT NULL REFERENCES node(node_id), parameter TEXT NOT NULL,
 warning_threshold REAL, critical_threshold REAL,
 sustain_seconds INTEGER NOT NULL CHECK(sustain_seconds>=0),
 enabled INTEGER NOT NULL DEFAULT 1 CHECK(enabled IN (0,1)), UNIQUE(node_id,parameter)
);
CREATE TABLE alert (
 alert_id TEXT PRIMARY KEY NOT NULL, node_id TEXT NOT NULL REFERENCES node(node_id), sensor_id TEXT,
 alert_type TEXT NOT NULL, severity TEXT NOT NULL CHECK(severity IN ('WARNING','CRITICAL','EMERGENCY')),
 priority INTEGER NOT NULL CHECK(priority BETWEEN 1 AND 3), message TEXT NOT NULL,
 event_time TEXT NOT NULL, received_at TEXT NOT NULL CHECK(received_at>=event_time),
 status TEXT NOT NULL DEFAULT 'ACTIVE' CHECK(status IN ('ACTIVE','ACKNOWLEDGED','RESOLVED')),
 acknowledged_at TEXT, resolved_at TEXT, UNIQUE(alert_id,node_id),
 FOREIGN KEY(sensor_id,node_id) REFERENCES sensor(sensor_id,node_id),
 CHECK(status!='ACKNOWLEDGED' OR acknowledged_at IS NOT NULL),
 CHECK((status='RESOLVED')=(resolved_at IS NOT NULL))
);
CREATE TABLE actuator_event (
 event_id TEXT PRIMARY KEY NOT NULL, node_id TEXT NOT NULL REFERENCES node(node_id), trigger_alert_id TEXT,
 actuator_type TEXT NOT NULL, action TEXT NOT NULL, reason TEXT, event_time TEXT NOT NULL,
 FOREIGN KEY(trigger_alert_id,node_id) REFERENCES alert(alert_id,node_id)
);
CREATE TABLE link_event (
 event_id TEXT PRIMARY KEY NOT NULL, node_id TEXT NOT NULL REFERENCES node(node_id),
 event_type TEXT NOT NULL CHECK(event_type IN ('LINK_DOWN','LINK_RESTORED')), event_time TEXT NOT NULL, details TEXT
);
CREATE TABLE message_delivery (
 message_id TEXT PRIMARY KEY NOT NULL, node_id TEXT NOT NULL REFERENCES node(node_id), message_type TEXT NOT NULL,
 priority INTEGER NOT NULL CHECK(priority BETWEEN 1 AND 3), qos INTEGER NOT NULL CHECK(qos BETWEEN 0 AND 2),
 aggregation_method TEXT NOT NULL CHECK(aggregation_method IN ('raw','60s','300s')),
 payload_bytes INTEGER NOT NULL CHECK(payload_bytes>=0), event_time TEXT NOT NULL,
 received_at TEXT NOT NULL CHECK(received_at>=event_time), replayed INTEGER NOT NULL CHECK(replayed IN (0,1)),
 payload_hash TEXT NOT NULL
);
CREATE TABLE alarm_evaluation (
 evaluation_id TEXT PRIMARY KEY NOT NULL, node_id TEXT NOT NULL REFERENCES node(node_id), parameter TEXT NOT NULL,
 started_at TEXT NOT NULL, decided_at TEXT NOT NULL CHECK(decided_at>=started_at), primary_value REAL,
 validation_value REAL, decision TEXT NOT NULL CHECK(decision IN ('SUPPRESSED','WARNING','CRITICAL','EMERGENCY')),
 reason TEXT, alert_id TEXT, FOREIGN KEY(alert_id,node_id) REFERENCES alert(alert_id,node_id),
 CHECK((decision='SUPPRESSED' AND alert_id IS NULL) OR (decision!='SUPPRESSED' AND alert_id IS NOT NULL))
);
-- Durable handoff, not an alternative telemetry database. Payloads are removed after Influx delivery.
CREATE TABLE telemetry_outbox (
 message_id TEXT PRIMARY KEY REFERENCES message_delivery(message_id), line TEXT NOT NULL,
 attempts INTEGER NOT NULL DEFAULT 0, last_error TEXT
);
-- Reserve Influx point identities so a new message ID cannot overwrite historical evidence.
CREATE TABLE telemetry_identity (
 sensor_id TEXT NOT NULL REFERENCES sensor(sensor_id), aggregation_method TEXT NOT NULL,
 event_time TEXT NOT NULL, message_id TEXT NOT NULL UNIQUE REFERENCES message_delivery(message_id),
 PRIMARY KEY(sensor_id,aggregation_method,event_time)
);
-- One most-recent observation per physical sensor for dashboard availability.
CREATE TABLE latest_reading (
 sensor_id TEXT PRIMARY KEY REFERENCES sensor(sensor_id), event_time TEXT NOT NULL,
 received_at TEXT NOT NULL, value REAL NOT NULL, aggregation_method TEXT NOT NULL
);
CREATE INDEX node_site ON node(site_id);
CREATE INDEX sensor_node ON sensor(node_id);
CREATE INDEX alert_status_time ON alert(status,severity,event_time);
CREATE INDEX alert_node_time ON alert(node_id,event_time);
CREATE INDEX delivery_node_time ON message_delivery(node_id,event_time);
CREATE INDEX delivery_method ON message_delivery(aggregation_method,received_at);
CREATE INDEX link_node_time ON link_event(node_id,event_time);
CREATE INDEX actuator_node_time ON actuator_event(node_id,event_time);
CREATE INDEX evaluation_node_time ON alarm_evaluation(node_id,decided_at);
