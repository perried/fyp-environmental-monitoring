ALTER TABLE site ADD COLUMN data_source TEXT NOT NULL DEFAULT 'device' CHECK(data_source IN ('device','sample'));
ALTER TABLE site ADD COLUMN sample_reference_at TEXT;
CREATE TABLE sample_seed (
 seed_id TEXT PRIMARY KEY, reference_at TEXT NOT NULL, created_at TEXT NOT NULL
);
-- Persisted demonstration fixtures only. Device history remains in InfluxDB.
CREATE TABLE sample_telemetry (
 sensor_id TEXT NOT NULL REFERENCES sensor(sensor_id), event_time TEXT NOT NULL,
 aggregation_method TEXT NOT NULL CHECK(aggregation_method IN ('raw','60s','300s')),
 value REAL, min_value REAL, max_value REAL, avg_value REAL,
 sample_count INTEGER NOT NULL CHECK(sample_count>0), window_seconds INTEGER NOT NULL,
 PRIMARY KEY(sensor_id,event_time,aggregation_method)
);
