CREATE TABLE IF NOT EXISTS actuator_control (
 node_id TEXT NOT NULL REFERENCES node(node_id),
 actuator TEXT NOT NULL CHECK(actuator IN ('fan','buzzer')),
 revision INTEGER NOT NULL CHECK(revision BETWEEN 1 AND 2147483647),
 mode TEXT NOT NULL CHECK(mode IN ('AUTO','ON','OFF')),
 expires_at INTEGER NOT NULL,
 requested_at TEXT NOT NULL,
 applied_revision INTEGER,
 reported_at TEXT,
 observed_at TEXT,
 output_on INTEGER CHECK(output_on IN (0,1)),
 effective_mode TEXT,
 override_reason TEXT,
 last_error TEXT,
 PRIMARY KEY(node_id,actuator)
);
