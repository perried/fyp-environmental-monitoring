CREATE TABLE IF NOT EXISTS node_configuration (
 node_id TEXT PRIMARY KEY REFERENCES node(node_id),
 revision INTEGER NOT NULL CHECK(revision BETWEEN 1 AND 2147483647),
 desired TEXT NOT NULL,
 applied_revision INTEGER,
 applied_at TEXT,
 last_error TEXT
);
