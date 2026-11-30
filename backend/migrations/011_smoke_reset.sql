-- Explicit, device-confirmed reset of a latched MQ-2 alarm.
CREATE TABLE IF NOT EXISTS smoke_reset (
 node_id TEXT PRIMARY KEY REFERENCES node(node_id),
 revision INTEGER NOT NULL,
 alert_id TEXT NOT NULL REFERENCES alert(alert_id),
 reason TEXT NOT NULL,
 requested_at TEXT NOT NULL,
 expires_at INTEGER NOT NULL,
 applied_revision INTEGER,
 reported_at TEXT,
 last_error TEXT
);
