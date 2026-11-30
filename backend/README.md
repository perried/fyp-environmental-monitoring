# CEMS database implementation

Implements `project docs/CEMS_Database_Design_Specification.docx` (September 2026), sections 5–12. SQLite stores relational metadata/events; InfluxDB 2.x stores historical telemetry. Python's standard library runs the local API; Paho is needed only for MQTT.

## Run locally

From the project root, with Python 3.11 or newer:

```powershell
python -m pip install -r backend/requirements.txt
python backend/server.py --seed
```

Open **http://127.0.0.1:8765/**. The original dashboard is the landing page and now uses the database. `/index.html` is the same application. Sample sites now use the same database-backed dashboard; `?sample=1` no longer switches to an in-memory simulator. The discarded standalone database page redirects to the dashboard. Static file hosting cannot provide database APIs.

Startup applies numbered migrations transactionally, sets SQLite `user_version=10`, enables WAL/foreign keys, and creates `backend/data/cems.sqlite3`. Existing data is retained: v2 adds site regions/settings and lower thresholds; v3 adds sample provenance and persisted demonstration history; v7 adds manual alert clearance evidence. `--seed` adds labelled lab site/node inventories once. It does **not** fabricate readings, alerts, thresholds or test results. Omit `--seed` for an empty inventory. Metadata, site settings, acknowledgments and clearance reasons survive refresh/restart. Deactivate sites instead of deleting history.

Configuration is loaded from `backend/.env`; environment variables take precedence. `.env` and the database are ignored by Git. `CEMS_DB` can override the database path; prefer an absolute path. `PORT` defaults to 8765. `STALE_SECONDS=180` controls sensor observation freshness. `NODE_OFFLINE_SECONDS=15` separately controls node connectivity using the last server receipt, including heartbeats. Both are configurable dashboard assumptions, not project acceptance criteria. The shorter connectivity timeout supports demonstrations without expiring readings published every 60 seconds.

The server starts MQTT ingestion automatically and stops it on Ctrl+C. Keep the
broker running separately. Do not also run `mqtt_ingest.py`: both would use the
same MQTT client ID and disconnect each other. Connection or storage failures
retry every five seconds without stopping the dashboard. Connection status and
errors appear in the server terminal. Use `--no-mqtt` for HTTP-only operation or
when deliberately running the standalone subscriber.

## Live simulated node

Run these in two terminals from the project root (Python 3.11+; install requirements above, or use `--no-mqtt` for HTTP only):

```powershell
# Terminal 1: dashboard and ingestion service
python backend/server.py
```

```powershell
# Terminal 2: generate and ingest readings every five seconds
python backend/simulate_node.py
```

Open **http://127.0.0.1:8765/#sites/SIM-SITE-001**. The simulator registers
`SIM-SITE-001`, `SIM-NODE-001` and seven sensors through the inventory APIs.
Names, sensor models and alert messages explicitly identify synthetic data.
These records use the normal device ingestion path, not the fixed sample fixture
path. Exclude `SIM-NODE-001` from physical experiment measurements.

The default cycle runs normal, heat, normal, humidity, normal, smoke, normal and
power-loss phases, each lasting 60 seconds, then repeats. It sends two temperature
readings, humidity, smoke, mains status, battery voltage and current. Hazard onset
creates alerts; recovery sends resolution messages, including for acknowledged
alerts. Repeated readings do not create duplicate alerts. No physical fan commands
or firmware sustain/cross-validation algorithm are simulated.

```powershell
# Keep the site healthy
python backend/simulate_node.py --scenario normal
# Demonstrate smoke; stop the previous simulator first
python backend/simulate_node.py --scenario smoke
# Send one healthy batch to demonstrate recovery
python backend/simulate_node.py --scenario normal --count 1
# Faster cycle, or an alternate backend port
python backend/simulate_node.py --interval 2 --phase-seconds 15 --url http://127.0.0.1:8765
```

Run only one simulator for this inventory at a time. Ctrl+C stops generation and
retains data; it does not fabricate a recovery. Readings become stale after the
configured timeout. On restart, simulator-owned active alerts are reconciled
against the new readings. Saved site settings are preserved and read each batch.
Initial limits (32 degrees C and 30–60% RH) and all generated values are illustrative,
not approved operating criteria. Custom limits may classify a normal scenario as
abnormal. Conflicting or disabled inventory causes an explicit error instead of
overwriting or re-enabling it.

The dashboard refreshes every 30 seconds; use Refresh for immediate updates.
Latest readings and alerts need only SQLite. **Trends requires InfluxDB** (setup
below); select raw history, because this simulator does not generate aggregates.
Without InfluxDB, accepted readings accumulate in the durable telemetry outbox
until it becomes available. Continuous simulation grows the database/outbox.

Transient ingestion failures retry the identical message up to three attempts;
validation/conflict errors stop immediately. Failed inventory setup can be rerun.
The generator has no disk-backed device queue: stopping during a failed send may
leave that message unsent. This is a dashboard integration tool, not evidence of
ESP32 delivery, hardware accuracy or firmware timing performance.

Verification: `python -m unittest discover -s backend/tests -p test_simulator.py -v`
uses the real HTTP handler and a temporary SQLite database, including scenario
onset/recovery, restart, saved limits, conflicts, invalid payloads and response-loss
deduplication. It does not connect to a real InfluxDB or MQTT broker.

## Persisted sample fleet

```powershell
python backend/sample_data.py
python backend/server.py
# Alternatively seed and start together:
python backend/server.py --seed-samples
```

The one-time seed adds 240 labelled sites, 240 nodes, 1,680 sensors, limits, latest readings, alerts, actuator/link events, illustrative delivery/evaluation records, and one day of raw/60s/300s history. IDs start with `SAMPLE-SITE-` or `SAMPLE-NODE-`; existing lab/device records remain intact. Re-running preserves names, deactivation, thresholds and acknowledgments. A conflicting identifier rolls back the seed. `CEMS_DB` and `.env` apply to both commands.

Samples are fixed at **8 September 2026, 10:30 CAT** (`2026-09-08T08:30:00.000000Z`). Their freshness/history ranges use this reference; device sites use current time. The dashboard labels sample provenance. New device ingestion cannot target sample nodes. Metadata/settings and acknowledgments use the normal persistent APIs.

Migration 003 stores demonstration history in SQLite `sample_telemetry`, a deliberate fixture-only extension to the specification's InfluxDB design. Device history still uses InfluxDB and the durable outbox. Samples need neither InfluxDB nor MQTT and never enter that outbox. Status channels have raw points only; numeric channels also have illustrative aggregates. Seven-day requests return the available one-day history. Delivery sizes, QoS, replay and alarm evaluations are synthetic examples, not measured experiment evidence. The old scenario generators remain as unserved reference code; there is no scenario reset in the application.

## Start InfluxDB and MQTT

For the native Windows broker configured on this laptop, see
[BROKER.md](BROKER.md). That setup is separate from the Docker option below.

Docker with Compose is required for this option:

```powershell
Copy-Item backend/.env.example backend/.env
# Edit backend/.env: replace token/password placeholders with locally generated secrets.
docker compose --env-file backend/.env -f backend/compose.yaml up -d
python -m pip install -r backend/requirements.txt
python backend/server.py --seed
```

In another terminal:

```powershell
python backend/server.py
```

Compose creates an InfluxDB `telemetry` bucket with unlimited retention and persistent volumes. Do not use `docker compose down -v` when retaining experiment evidence. Setup variables apply only to an empty volume; changing `.env` does not rotate existing credentials. The adapter uses InfluxDB **2.x** HTTP APIs and Flux; InfluxDB 3 is not compatible with its history queries.

The subscriber accepts `cems/<node_id>/messages`, checks topic/body identity, and uses the shared ingestion contract. The local Mosquitto example allows anonymous access only through a loopback-bound host port. For physical ESP32 connections, configure broker authentication, per-node topic ACLs and TLS before exposing a LAN listener; then set MQTT credentials/CA variables. The web server binds to loopback and has no multi-user authentication.

The HTTP server runs the outbox worker every five seconds. InfluxDB downtime does not lose an accepted message: one SQLite transaction commits delivery evidence, latest reading and pending Influx line. Successful writes remove only the pending line. A retry uses the same tags and original timestamp, making the Influx write idempotent. The HTTP server runs MQTT ingestion and drains the queue in the same process. Stop/restart retains pending work.

## Pages

| Page | Database behavior |
| --- | --- |
| Dashboard | Original four condition cards, priority alerts, room focus and recorded alert-history chart |
| Remote sites | Add/edit/deactivate/reactivate sites; preserve historical ownership |
| Devices | Register nodes under sites and sensors under nodes; firmware/model/cross-check metadata |
| Site details | Existing management panel saves site temperature/humidity limits atomically to all nodes; no firmware command implied |
| Alerts | Search/filter active and acknowledged records; persist acknowledgment independently of resolution |
| Trends | Per-sensor raw/60s/300s time ranges from InfluxDB, chart and exact-value table |
| Event history | Device-reported link transitions, local actuator actions and resolved alerts |
| Evaluation | Delivery latency/replay/QoS/payload evidence, bandwidth totals and alarm decisions |

Inventory and unresolved alerts are loaded completely, then filtered/paginated in the original UI. Event/delivery/evaluation pages load their latest 500 records; resolved alert history loads the 500 most recent resolutions. Bandwidth totals cover all delivery rows. Trends returns up to 1,000 newest sensor points. The dashboard refreshes every 30 seconds, pausing while editing or viewing Trends. Manual Refresh retries failures.

## Design decisions and boundaries

- The nine specified tables retain the document's names and fields. Additions: site/node enabled flags, site region, `site_settings` and `threshold_rule.lower_threshold`; delivery payload hash; durable telemetry outbox; one-record-per-sensor latest cache; point identity ledger. These support the existing UI and reliable handoff without replacing InfluxDB history.
- IDs and ownership are immutable in the API. Foreign keys restrict deletion; composite foreign keys prevent linking a sensor/alert from another node. Timestamps are normalized UTC with six fractional digits before comparing/storing.
- Site limits are saved NOC configuration and used by the connected UI to classify fresh observations; they do not generate/resolve stored alerts or prove firmware deployment. No defaults are seeded. Migration 002 extends the design with a lower humidity threshold so the existing lower/upper UI can persist. Temperature maps to node `critical_threshold`; upper humidity maps to `warning_threshold`; lower humidity maps to `lower_threshold`. New nodes inherit saved site settings. Existing sustain durations are preserved; newly created rules use 0 seconds as an unfiltered configuration value. Firmware deployment/filtering remains unimplemented.
- Accepted node traffic updates `last_seen` by receipt time. Reading freshness uses event time, so replay does not make old measurements current. A recorded link-down state remains visible until restoration is reported. Link, receipt and reading freshness remain separate evidence.
- Acknowledged alerts remain unresolved. Only a validated resolution message changes them to RESOLVED. Dashboard actions do not command hardware.
- `payload_bytes` counts UTF-8 JSON body bytes, excluding MQTT/IP headers. HTTP ingestion records QoS 0; MQTT records the QoS observed by the subscriber. This is not proof of end-to-end delivery or total network bandwidth.
- P4 records capture suppression/confirmation evidence but lack independent ground-truth labels. The page does not claim a measured false-positive rate.
- The proposal's 60-second sustain rule and 30-second detection target need reconciliation during firmware design. No physical performance claims are made here.

## Checks

```powershell
python -m unittest discover -s backend/tests -v
python -m compileall -q backend
node --check frontend/app.js
node --check frontend/live.js
node --check frontend/dashboard.js
node --check frontend/workspace.js
node --test frontend/tests/workspace.test.cjs frontend/tests/live.test.cjs
```

Validated: 16 backend tests, 9 connected dashboard behavior tests and all 10 original simulator tests. Covers v1→v2 migration, saved settings/new-node inheritance, restart persistence, full unresolved-alert coverage, original landing-page routing, foreign keys, payload rollback, replay/conflicts, aggregation, alert lifecycle and API errors. Influx calls are mocked. Frontend tests use a minimal DOM; they are not visual verification.

Environment limitations: Docker, Mosquitto and InfluxDB were not installed, so real broker/Influx integration could not be run. Browser inventory was empty and opening the in-app browser failed. Desktop/mobile appearance and real keyboard/dialog behavior remain unverified. Manual QA: 1280×720 and 390×844; navigation, add/edit/deactivation, invalid forms, acknowledgment, history loading/empty/error, Tab/Escape, refresh failure/recovery.

External implementation references: [InfluxDB 2 API quick start](https://docs.influxdata.com/influxdb/v2/api/quick-start/) and [Eclipse Paho Python documentation](https://eclipse.dev/paho/clients/python/docs/).

Back up SQLite with its online backup API or stop both Python processes before copying the database; do not copy only the main file during WAL writes. Back up InfluxDB separately. Test evidence has no automatic retention deletion.

The ESP32 now generates temperature/smoke alerts and recovery events; see
`node/MQTT.md` for the detection rules and bounded NVS queue. MQTT ingestion
returns application receipts only after alert/resolution storage succeeds.
Run `python -m unittest discover -s backend/tests -v` for validation. When a local
Mosquitto executable is available, `test_alert_transport.py` starts an isolated
loopback broker and temporary database to test alert creation, retries,
acknowledgment, recovery and receipts without touching live telemetry.

Migration 004 preserves timestamps and records `clock_skew_ms` for messages up to two seconds ahead of receipt. Larger future timestamps are rejected. Existing delivery/alert records migrate with zero skew; foreign-key integrity is checked before committing. See API.md for the contract.

## Single-sensor room inventory

Migration 005 runs when Store starts. It disables TEMP02/HUM02/SMK02 for
NODE001 and NODE002 and removes their paired validation metadata, retaining all
observations and alerts. Active DHT channels are labelled DHT11. Disabled
channels reject new telemetry and are excluded from dashboard coverage. New
seeded room inventories omit TEMP02; historical SAMPLE nodes remain unchanged.
NODE001 belongs to SITE001 and NODE002 to SITE002. Room alerts are generated
locally from sustained readings, without comparing rooms. Existing telemetry
and alert JSON schemas remain unchanged; see node/MQTT.md for units, IDs,
timing, invalid-read behavior and severity rules.

Run `python backend/server.py` and verify with
`python -m unittest discover -s backend/tests -v`.

## Event-only mains power

Physical firmware sends a node-level `alert` envelope with `alert_type: POWER_LOSS`,
`severity: CRITICAL`, `priority: 2`, unique `message_id`/`alert_id`, `node_id`,
`message` and timezone-explicit UTC `event_time`. Restoration is a `resolution`
envelope with the same `alert_id`, new `message_id`, node ID, priority 2 and
UTC restoration time. There is no power value/unit or periodic power telemetry.
Existing power metadata and historical readings are retained for compatibility.
Validation, deduplication and post-commit MQTT receipts match other alerts;
invalid payloads receive no stored receipt and must be investigated.

`GET /api/snapshot` adds `power_state`: one record per node with a recorded
POWER_LOSS episode, containing `node_id`, `alert_id`, `status`, integer `lost`
(1 active/acknowledged, 0 resolved), and UTC `event_time` (loss or restoration).
It is computed independently of the 500-row resolved-history limit. Nodes with
no recorded power episode have no entry, so their power state is unknown.
The dashboard uses these events and heartbeat freshness, ignoring old power
readings. An outage remains unresolved until its device resolution arrives;
acknowledgment and elapsed time cannot clear it. A disconnected node's current
power is unknown, while its last event and unresolved alerts remain available.

## Threshold research and duplex settings

See [threshold sources and limitations](THRESHOLDS.md). New device sites use
an editable 27 C high-temperature / 40-55 %RH humidity profile. Existing custom
limits remain unchanged. Site saves queue per-node configuration in SQLite;
the MQTT worker publishes retained desired values and consumes device application
acknowledgments. Snapshot `node_configuration` distinguishes saved from applied.
No separate configuration process is required. Upload the updated firmware to
activate reception. See [the complete protocol](API.md#duplex-threshold-configuration-schema-6).

## Remote actuator controls

Site details supports fan and buzzer AUTO/ON/OFF commands with ten-minute manual leases, device acknowledgments and protected local outputs. See [protocol and manual firmware rollout](ACTUATORS.md).

## Objective 4 temperature diagnostics

Migration 009 adds validated raw/filtered temperature state history and latest
state in the existing snapshot API. The ESP32 now shares median-5, 10-second
confirmation and configurable hysteresis between alarms and fan control.
See ../node/OBJECTIVE4.md for setup, repeatable evaluation, defaults and demo
steps; ../node/evaluation/VALIDATION.md records actual software checks and
remaining physical validation. Restart the backend before connecting updated
firmware. Existing raw telemetry and alert lifecycle APIs remain compatible.

## Objective 2 store-and-forward (19 November 2026)

Migration 010 preserves existing data and adds clock/source metadata to alert and delivery history. SQLite uses WAL and FULL synchronous commits. MQTT sends application receipts for committed alert, resolution, telemetry and heartbeat messages, including identical retries; database failures produce no receipt. The existing dashboard displays replayed alerts with original event/receipt times, labels simulated alerts and marks unknown UTC explicitly. Start the updated backend before the updated firmware. See [the complete implementation and demonstration guide](../node/OBJECTIVE2.md) and [observed software results](../node/evaluation/objective2/Report.md). Tests continue to use temporary databases and isolated loopback brokers.
