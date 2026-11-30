ALTER TABLE alert ADD COLUMN clock_quality TEXT NOT NULL DEFAULT 'utc' CHECK(clock_quality IN ('utc','unknown'));
ALTER TABLE alert ADD COLUMN event_uptime_ms INTEGER;
ALTER TABLE alert ADD COLUMN simulated INTEGER NOT NULL DEFAULT 0 CHECK(simulated IN (0,1));
ALTER TABLE message_delivery ADD COLUMN clock_quality TEXT NOT NULL DEFAULT 'utc' CHECK(clock_quality IN ('utc','unknown'));
ALTER TABLE message_delivery ADD COLUMN event_uptime_ms INTEGER;
ALTER TABLE message_delivery ADD COLUMN simulated INTEGER NOT NULL DEFAULT 0 CHECK(simulated IN (0,1));
