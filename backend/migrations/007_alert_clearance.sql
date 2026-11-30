-- Operator closure is distinct from device-confirmed recovery.
CREATE TABLE IF NOT EXISTS alert_clearance (
    alert_id TEXT PRIMARY KEY REFERENCES alert(alert_id),
    reason TEXT NOT NULL CHECK(length(trim(reason)) BETWEEN 3 AND 500),
    cleared_at TEXT NOT NULL,
    device_resolved_at TEXT
);
