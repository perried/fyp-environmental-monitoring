ALTER TABLE site ADD COLUMN region TEXT;
ALTER TABLE threshold_rule ADD COLUMN lower_threshold REAL;
CREATE TABLE site_settings (
 site_id TEXT PRIMARY KEY REFERENCES site(site_id),
 temperature REAL NOT NULL CHECK(temperature BETWEEN -40 AND 80),
 humidity_low REAL NOT NULL CHECK(humidity_low BETWEEN 0 AND 100),
 humidity_high REAL NOT NULL CHECK(humidity_high BETWEEN 0 AND 100 AND humidity_high>humidity_low),
 updated_at TEXT NOT NULL
);
