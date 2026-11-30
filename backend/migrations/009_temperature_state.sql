-- Additive diagnostic history; raw telemetry and alert lifecycle remain intact.
CREATE TABLE IF NOT EXISTS temperature_state (
 message_id TEXT PRIMARY KEY REFERENCES message_delivery(message_id),
 node_id TEXT NOT NULL REFERENCES node(node_id),
 event_time TEXT NOT NULL,
 raw_c REAL,
 filtered_c REAL,
 status TEXT NOT NULL,
 active INTEGER NOT NULL,
 fan_on INTEGER NOT NULL,
 severity TEXT NOT NULL,
 last_alarm_epoch INTEGER NOT NULL
);
CREATE INDEX IF NOT EXISTS temperature_state_latest ON temperature_state(node_id,event_time DESC);
