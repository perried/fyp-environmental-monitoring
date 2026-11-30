-- Preserve original UTC timestamps and explicitly record bounded clock faults.
CREATE TABLE alert_new (
 alert_id TEXT PRIMARY KEY NOT NULL, node_id TEXT NOT NULL REFERENCES node(node_id), sensor_id TEXT,
 alert_type TEXT NOT NULL, severity TEXT NOT NULL CHECK(severity IN ('WARNING','CRITICAL','EMERGENCY')),
 priority INTEGER NOT NULL CHECK(priority BETWEEN 1 AND 3), message TEXT NOT NULL,
 event_time TEXT NOT NULL, received_at TEXT NOT NULL CHECK(received_at>=event_time OR clock_skew_ms>0),
 status TEXT NOT NULL DEFAULT 'ACTIVE' CHECK(status IN ('ACTIVE','ACKNOWLEDGED','RESOLVED')),
 acknowledged_at TEXT, resolved_at TEXT,
 clock_skew_ms INTEGER NOT NULL DEFAULT 0 CHECK(clock_skew_ms BETWEEN 0 AND 2000),
 UNIQUE(alert_id,node_id),
 FOREIGN KEY(sensor_id,node_id) REFERENCES sensor(sensor_id,node_id),
 CHECK(status!='ACKNOWLEDGED' OR acknowledged_at IS NOT NULL),
 CHECK((status='RESOLVED')=(resolved_at IS NOT NULL))
);
INSERT INTO alert_new SELECT *, 0 FROM alert;
DROP TABLE alert;
ALTER TABLE alert_new RENAME TO alert;
CREATE TABLE message_delivery_new (
 message_id TEXT PRIMARY KEY NOT NULL, node_id TEXT NOT NULL REFERENCES node(node_id), message_type TEXT NOT NULL,
 priority INTEGER NOT NULL CHECK(priority BETWEEN 1 AND 3), qos INTEGER NOT NULL CHECK(qos BETWEEN 0 AND 2),
 aggregation_method TEXT NOT NULL CHECK(aggregation_method IN ('raw','60s','300s')),
 payload_bytes INTEGER NOT NULL CHECK(payload_bytes>=0), event_time TEXT NOT NULL,
 received_at TEXT NOT NULL CHECK(received_at>=event_time OR clock_skew_ms>0), replayed INTEGER NOT NULL CHECK(replayed IN (0,1)),
 payload_hash TEXT NOT NULL,
 clock_skew_ms INTEGER NOT NULL DEFAULT 0 CHECK(clock_skew_ms BETWEEN 0 AND 2000)
);
INSERT INTO message_delivery_new SELECT *, 0 FROM message_delivery;
DROP TABLE message_delivery;
ALTER TABLE message_delivery_new RENAME TO message_delivery;
CREATE INDEX alert_status_time ON alert(status,severity,event_time);
CREATE INDEX alert_node_time ON alert(node_id,event_time);
CREATE INDEX delivery_node_time ON message_delivery(node_id,event_time);
CREATE INDEX delivery_method ON message_delivery(aggregation_method,received_at);
