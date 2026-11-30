# CEMS API and message contract v1

JSON endpoints share the local dashboard origin. No CORS access is enabled. POST/PATCH require `Content-Type: application/json`; body limit 64 KiB. Errors return `{"error":"explanation"}`: 400 invalid input, 403 cross-origin write, 409 conflicting identity/integrity failure, 413 size, 415 media type, 404 unknown route, 503 unavailable storage. Failed ingestion leaves no partial relational records.

## Dashboard endpoints

| Method / path | Fields and behavior |
| --- | --- |
| GET `/api/snapshot` | Arrays for all nine tables; latest readings; all-record counts/bandwidth groups; pending telemetry, server time, stale timeout and Influx configuration presence |
| POST `/api/records/site` | Required `site_id`, `site_name`; optional `location`, `description`, `region`, `enabled` |
| POST `/api/records/node` | Required `node_id`, `site_id`, `node_name`; optional `firmware_version`, `installed_at`, `enabled` |
| POST `/api/records/sensor` | Required `sensor_id`, `node_id`, `sensor_type`; optional `model`, `validation_group`, `enabled`; unit derived/validated |
| POST `/api/records/threshold_rule` | Required `node_id`, `parameter`, integer `sustain_seconds >= 0`; optional finite `warning_threshold`, `critical_threshold`, `enabled` |
| PATCH `/api/records/<table>/<id>` | Mutable metadata fields only; identities, ownership, parameter, sensor type and unit immutable |
| POST `/api/sites/<site_id>/settings` | Required finite `temperature` (°C, -40..80), `humidity_low` and `humidity_high` (% RH, 0..100, low < high). Atomic site settings and all-node threshold update; returns saved settings |
| POST `/api/nodes/<node_id>/actuators/<actuator>` | `<actuator>` is `fan` or `buzzer`; body exactly `{"mode":"AUTO"}`, `{"mode":"ON"}` or `{"mode":"OFF"}`. Saves a per-node revision, returns 200 with desired state; enabled device nodes/sites only. Invalid input: 400. Saving is not device confirmation. See [actuator protocol](ACTUATORS.md). |
| POST `/api/alerts/<alert_id>/acknowledge` | Body `{}`; ACTIVE → ACKNOWLEDGED with NOC time; idempotent for acknowledged/resolved alerts |
| POST `/api/alerts/<alert_id>/clear` | Required string `reason`, trimmed length 3–500. ACTIVE/ACKNOWLEDGED → RESOLVED; retains detection and acknowledgment. Repeated calls preserve the first closure. Invalid reason or unknown alert: 400. |
| GET `/api/history?sensor_id=N1_TEMP01&hours=24&method=raw` | `rows`: newest 1,000 stored points; hours 1/24/168, methods raw/60s/300s; sample sites read SQLite, device sites read Influx (503 if unavailable) |
| POST `/api/ingest` | Local test/bridge ingestion; 202 after durable SQLite commit, not confirmation of Influx write |

Creation returns 201 with the saved record; updates return 200. `enabled` is boolean or integer 0/1. Nullable values use null, not empty strings. `created_at` and `last_seen` are server-owned. Full relational fields/constraints are in `migrations/001_initial.sql`.

Snapshot contains all site/node/sensor/threshold metadata and all unresolved alerts, plus the newest 500 resolved alerts, and 500 records per event/delivery/evaluation table. `site_settings` contains persisted room limits; `latest_link` contains each node's latest event-time transition. `counts` and `bandwidth` cover all records; `latest` has at most one observation per sensor. `influx_configured` indicates token presence, not service health.

Schema migration 002 adds `site.region`, nullable `threshold_rule.lower_threshold`, and `site_settings(site_id, temperature, humidity_low, humidity_high, updated_at)`. IDs/units follow the existing conventions; `updated_at` is server UTC. Room temperature maps to each node's critical temperature threshold. Upper humidity maps to warning_threshold and lower humidity to lower_threshold. Changes are transactional across all site nodes and are inherited by nodes subsequently registered at the site. Saving site limits sets temperature/humidity confirmation durations to the fixed 60-second firmware policy. The original design had no lower-bound field; this explicit extension supports the existing dashboard without discarding the user's low-humidity setting. Saving settings never resolves a stored alert. Device delivery and application acknowledgment are described below.

## Manual alert clearance (schema 7)

Migration 007 adds `alert_clearance`: `alert_id` references the original alert, `reason` records the operator's explanation, `cleared_at` is server UTC, and nullable `device_resolved_at` records a later matching device recovery. The local dashboard has no operator authentication, so this record does not identify a person. Snapshot alert rows expose `clearance_reason`, `cleared_at`, `device_resolved_at`, and `resolution_source` (`manual`, `device`, or null while open). All timestamps are ISO 8601 UTC. Manual closure sets `resolved_at` to server time (or detection time if bounded clock skew places it ahead), removing the record from active counts without deleting history. A late device recovery preserves manual closure evidence. MQTT replay cannot reopen the same alert; a new episode requires a new alert ID. Manual closure sends no commands and does not silence node alarms or reset firmware alert state. Power state remains lost until a matching device recovery arrives, even if the operator clears its alert. Readings and connectivity are unchanged. Disconnecting or receiving a normal reading alone does not automatically clear an unmatched alert.

## Common ingestion envelope

| Field | Contract |
| --- | --- |
| `message_id` | Stable unique ID, preserved on retry and MicroSD replay |
| `node_id` | Registered enabled node under an enabled site |
| `message_type` | telemetry, alert, resolution, heartbeat, link_event, actuator_event or alarm_evaluation |
| `event_time` | ISO 8601 with explicit timezone; normalized UTC; up to 2 seconds ahead of NOC receipt time is accepted with recorded clock skew |
| `priority` | Integer 1–3; 1 highest; separate from severity |
| `replayed` | Optional boolean/0/1, default false; true when sent from the edge queue |
| `aggregation_method` | raw, 60s or 300s, default raw |

All IDs use 1–80 ASCII letters, digits, underscores or hyphens; both SITE001 and SITE-001 are valid. IDs must never be reused. UTC timestamps are displayed in browser local time. The NOC adds `received_at`, actual JSON `payload_bytes`, transport QoS and canonical payload hash. Sending lookalike fields does not override them. JSON numbers must be finite. Undocumented fields participate in deduplication but are not persisted as application fields; send only documented fields.

Logical retries return `duplicate:true`, preserving the original receipt evidence. Changing only `replayed` does not change logical identity. Reusing a message ID with different content returns 409. An identical telemetry sample under a new message ID (for example, an offline checkpoint of a previously published sample) commits its own delivery identity and receives a storage receipt, without inserting another sensor/method/event-time Influx point or outbox entry. The complete original wire identity must match after substituting only the original message ID, with `replayed` excluded as usual. This returns `point_duplicate:true` and `telemetry_queued:false`; unchanged-ID retries still return `duplicate:true`. Different content at an existing point returns 409; MQTT logs and transport-acknowledges that conflict without issuing a storage receipt or disconnecting ingestion. Timestamps more than 2 seconds ahead are rejected (HTTP 400; MQTT logs and acknowledges the invalid message). For accepted future timestamps, the server records `clock_skew_ms` as the positive event-minus-receipt difference rounded up to milliseconds (1?2000; otherwise 0) on `message_delivery` and, for alert messages, `alert`. Both UTC timestamps remain unchanged. This field is server-owned; sender values cannot override it. Retries preserve original receipt/skew evidence. Snapshot responses expose these fields and `clock_skew_tolerance_seconds: 2`; the UI labels negative delivery intervals as clock skew rather than network delay. This is a bounded operational allowance, not proof of clock accuracy.

MQTT topic: `cems/<node_id>/messages`; the body node must match. Valid QoS 1/2 messages are acknowledged after SQLite commit. Invalid messages are logged/acknowledged to avoid poison redelivery; correct them at the producer. Unexpected persistence failures stop the subscriber without acknowledgment; restart to allow broker redelivery. Paho sessions do not prove end-to-end exactly-once transport across every crash; persistent firmware replay IDs remain necessary.

## Telemetry

Requires `sensor_id`, `sensor_type` matching an enabled same-node sensor. Site and unit derive from inventory.

| Type | Unit / meaning |
| --- | --- |
| temperature | °C |
| humidity | %RH, 0–100 |
| smoke | raw 0 clear / 1 detected; not uncalibrated MQ-2 ADC/ppm |
| power | raw 0 mains absent / 1 mains present |
| current | A; convert mA at producer |
| battery_voltage | V |

Raw requires numeric `value`. Status sensors require raw 0/1. Aggregates require finite `min`, `max`, `avg`, integer `sample_count > 0`, `min <= avg <= max`. Humidity extrema must remain 0–100. Aggregate `event_time` is window end. Window size derives from method.

```json
{"message_id":"sample-t1","node_id":"NODE001","message_type":"telemetry","sensor_id":"N1_TEMP01","sensor_type":"temperature","event_time":"2026-09-10T00:20:00Z","aggregation_method":"60s","min":31.2,"max":32.0,"avg":31.6,"sample_count":12,"priority":3,"replayed":false}
```

Influx measurement `telemetry`: tags `site_id`, `node_id`, `sensor_id`, `sensor_type`, `aggregation_method`; fields `value` for raw or `min_value`, `max_value`, `avg_value` for aggregate, plus integer `sample_count`, `window_seconds`. Timestamp uses original event time with microsecond precision. Latest cache prefers newer event time, then raw before 60s before 300s on ties. Late replay enters history without replacing newer observations.

## Alerts and resolution

Alert requires `alert_id`, `alert_type`, `severity` WARNING/CRITICAL, nonempty `message`; optional same-node `sensor_id`. Creates ACTIVE status. NOC owns receipt/lifecycle timestamps. Retry the original envelope ID; another message ID cannot recreate the alert ID.

```json
{"message_id":"sample-a1","node_id":"NODE001","message_type":"alert","alert_id":"sample-alert-1","alert_type":"HIGH_TEMPERATURE","severity":"CRITICAL","priority":2,"event_time":"2026-09-10T00:24:12Z","message":"Test: both temperature sensors confirm sustained high temperature"}
```

Resolution requires a same-node `alert_id` and `event_time >=` onset. Sets RESOLVED/`resolved_at` once, retaining acknowledgment. Operator acknowledgment does not resolve hazards.

```json
{"message_id":"sample-r1","node_id":"NODE001","message_type":"resolution","alert_id":"sample-alert-1","priority":2,"event_time":"2026-09-10T00:26:00Z"}
```

## Additional event fields

| message_type | Required beyond envelope | Optional |
| --- | --- | --- |
| heartbeat | none | none |
| link_event | `event_id`, `event_type` LINK_DOWN/LINK_RESTORED | `details` |
| actuator_event | `event_id`, `actuator_type`, `action` | `reason`, same-node `trigger_alert_id` |
| alarm_evaluation | `evaluation_id`, `parameter`, `started_at`, `decided_at`, `decision` | finite `primary_value`, `validation_value`, `reason`, conditional `alert_id` |

SUPPRESSED decisions have no alert. WARNING/CRITICAL decisions require an existing same-node alert with matching severity. `started_at <= decided_at <= received_at + 2 seconds`; envelope `event_time` equals `decided_at`. Values use parameter units. Actuator/link event times are actual local action/transition times. Dependent events arriving before their alert are rejected; producers must retry after the referenced alert arrives.

JSON byte count excludes transport headers. Re-serialization through an HTTP bridge measures the bridge body, not original device bytes. Use original MQTT payloads for P2/P3 measurements.

## Live simulator producer

`python backend/simulate_node.py` uses the existing inventory/settings endpoints
and `/api/ingest` without changing this contract. Inventory: `SIM-SITE-001`,
`SIM-NODE-001`; sensor IDs append `-TEMP01`, `-TEMP02`, `-HUM01`, `-SMK01`,
`-PWR01`, `-BAT01`, `-CUR01`. Units and status meanings follow Telemetry above.
Messages use `SIM-M-<uuid>`, alerts `SIM-A-<uuid>`, current timezone-aware UTC
event times, and raw aggregation. Transport evidence is HTTP QoS 0.

These are synthetic records on the ordinary `device` path, explicitly labelled in
inventory and alert messages; they are not physical experiment evidence. Threshold
alerts use priority 2, smoke/power loss priority 1, telemetry priority 3. Recovery
uses the matching alert ID. IDs and event times remain unchanged during an HTTP
retry. Only transient network/502/503/504 errors retry (three attempts); other
API errors stop the producer. There is no persistent edge replay queue.

## Stored sample fixtures (migration 003)

`site.data_source` is server-owned `device` (default) or `sample`; `site.sample_reference_at` is the fixed UTC ISO 8601 snapshot for sample sites (null for device sites). Sample IDs use `SAMPLE-SITE-001` / `SAMPLE-NODE-001`; sensors append `-TEMP01`, `-TEMP02`, `-HUM01`, `-SMK01`, `-PWR01`, `-BAT01`, or `-CUR01`. Units are ?C, %RH, status 0/1, V and A respectively; smoke 1 means detected and power 0 means mains lost.

Sample history returns `{"rows":[...],"source":"sample","reference_at":"2026-09-08T08:30:00.000000Z"}`. Each row has `_time` (original UTC event/window end), `value`, `min_value`, `max_value`, `avg_value`, `sample_count`, and `window_seconds`. Raw rows have numeric value and null aggregate fields; aggregate rows have null value and numeric extrema/average. Results are newest first, within the inclusive requested range ending at the snapshot, with at most 1,000 rows. Empty ranges/methods return `rows: []`; invalid ranges/methods return 400. Device responses retain `{"rows":[...]}` with a current-time range.

The seed is an explicit local CLI action, not a public API or a read-time generator. Sample metadata, settings and acknowledgments persist through existing endpoints. POST `/api/ingest` rejects sample nodes with 400 and commits nothing. Sample delivery/evaluation records are illustrative; use site/node ownership to exclude them from measured device experiments.

## MQTT application receipts for node alerts

After committing an alert or resolution (including an identical retry), ingestion
publishes `{"message_id":"<accepted envelope ID>","status":"stored"}` to
`cems/<node_id>/receipts`, QoS 1, retain false. The node subscribes only to its own
receipt topic and removes only the matching head of its durable event queue.
The receipt confirms database acceptance, not operator acknowledgment. Rejected
messages get no storage receipt. A lost receipt causes the node to resend the
original message; normal deduplication sends another receipt. Telemetry and
heartbeats do not use these receipts. Topic/body identity validation still applies.
# Event-only power

Device power uses node-level `alert` messages (`alert_type: POWER_LOSS`,
`severity: CRITICAL`, `priority: 2`) and matching `resolution` messages.
Both include `node_id`, unique `message_id`, episode `alert_id`, and UTC
`event_time`; the opening alert also includes `message`. No periodic power
reading, sensor ID, unit or numeric value is required. Delivery receipts,
validation errors and deduplication follow the existing alert contract.

The snapshot's `power_state` array contains the latest power episode per node:
`node_id`, `alert_id`, `status`, integer `lost` (1 unresolved, 0 resolved), and
UTC `event_time` (loss time or resolution time). No entry means unknown.
These records are independent of the resolved-alert history limit. Heartbeat
freshness determines whether the dashboard can describe that state as current.


## Duplex threshold configuration (schema 6)

Saving site settings atomically updates the site and creates a desired
configuration for each device node. Identical saves keep the same revision;
changed limits increment that node's revision (positive integer, at most
2147483647). Sample sites are excluded. Newly registered device sites use the
editable 27 C / 40-55 %RH profile; new nodes inherit their site's saved limits.
The first rollout initializes existing device sites only where settings are absent.
Existing custom limits and historical alerts are preserved.

Every five seconds the combined MQTT worker publishes each enabled device's
latest configuration to `cems/<node_id>/config`, QoS 1, retained:

```json
{"schema_version":1,"node_id":"NODE001","revision":1,"temperature":27.0,"humidity_low":40.0,"humidity_high":55.0}
```

Temperature is degrees C (-40..80); humidity is %RH (0..100, low < high).
There is no command timestamp: integer revision is the ordering authority.
Retained delivery handles reconnect; periodic republication repairs a restarted
broker or lost application acknowledgment. The SQLite desired state survives
backend restart. Disabled nodes/sites are not republished; their last retained
configuration can remain on the broker, so inventory deactivation is not a
remote shutdown command.

After validation and NVS persistence, firmware publishes to
`cems/<node_id>/config/ack`, QoS 1, not retained:

```json
{"schema_version":1,"node_id":"NODE001","revision":1,"status":"applied","temperature":27.0,"humidity_low":40.0,"humidity_high":55.0,"error":""}
```

The applied values are checked against desired values (absolute tolerance
0.0001 for device floats). `status: rejected` includes `error` such as
`invalid_limits`, `stale_revision`, `revision_conflict` or `storage_failed`.
Malformed identity/version messages are ignored by firmware with a serial
message. Invalid or spoofed acknowledgments cannot mark settings applied.
Old revisions cannot acknowledge a newer save. Broker QoS acknowledgment is
not device application acknowledgment. Backend storage failures withhold the
MQTT acknowledgment; validation errors are logged/acknowledged without mutation.

`GET /api/snapshot` adds `node_configuration` containing `node_id`, `revision`,
`applied_revision`, `applied_at` (backend UTC receipt time), and `last_error`.
The UI displays pending/applied/rejected independently per node and continues
refreshing this status without replacing unsaved threshold inputs.

Firmware stores the last accepted configuration in the `cems-config` NVS
namespace. Duplicate revisions re-acknowledge without writing flash. Stale
revisions and conflicting reuse of a revision are rejected. A new revision
resets confirmation timers; existing alert episodes resolve only after valid
sustained recovery. Temperature uses median-5, the configured high limit and
10-second CRITICAL confirmation; the fan follows the confirmed alarm. Recovery
requires 10 filtered seconds at or below the limit minus 1 C (firmware-configurable).
Humidity outside the configured range for 60 seconds produces a WARNING;
recovery requires 10 seconds inside the range with up to 2 %RH hysteresis
(capped at one quarter of the range). Invalid readings do not clear hazards.
Smoke and power behavior remain independent of these limits. The journal is
version 3 and migrates version 1/2 episodes and pending events in place.

A fresh device uses the documented 27 C / 40-55 %RH fallback until it receives
its site configuration. Restoring an older database or erasing a device's NVS
can leave server and device revisions out of step. For `stale_revision` or
`revision_conflict` on the current desired revision, the backend advances one
revision and republishes the same desired values on its normal five-second
cycle until accepted. Duplicate/delayed acknowledgments cannot advance a newer
revision or mark it applied. Other errors remain rejected. The last error stays
visible until a matching applied acknowledgment arrives. At revision 2147483647
recovery stops with the error intact; revisions never wrap. Device NVS is not
erased or downgraded. The same recovery applies independently to each actuator,
preserving mode, request time and absolute expiry (see ACTUATORS.md).
The current fields do not monitor low-temperature or dew-point boundaries and
do not establish compliance with the complete ASHRAE environmental envelope.
# Objective 4 diagnostic extension (migration 009)

The existing QoS-1, non-retained `cems/<node_id>/messages` heartbeat may include
`temperature_state`. Legacy heartbeats and raw telemetry are unchanged. The
envelope retains unique message_id, registered node_id, ISO-8601 UTC event_time
(sample time), message_type `heartbeat` and priority 3. Updated nodes report
approximately every 2 seconds while connected with synchronized UTC:

```json
{"raw_c":30.2,"filtered_c":29.8,"status":"PENDING","active":false,"fan_on":false,"severity":"NONE","last_alarm_epoch":0}
```

These are the fields inside temperature_state. raw_c/filtered_c are °C in
[-40,80] or null for unavailable values. Invalid DHT22 reads produce raw_c=null,
filtered_c=null and SENSOR_FAULT; missing readings never mean zero. Status is
NORMAL, WARMUP (fewer than five fresh samples), PENDING, ALARM or SENSOR_FAULT.
active and fan_on are JSON booleans. A fault can coexist with active=true; no
fault implies recovery. Severity is CRITICAL while active, otherwise WARNING
for fault or pending validation and NONE otherwise (legacy PENDING/NONE is accepted). fan_on is commanded GPIO state, without feedback.
last_alarm_epoch is UTC seconds of latest locally timestamped alarm onset in
this boot, or 0 when unavailable. Alert history supplies previous alarm times.

SQLite temperature_state preserves diagnostic samples; snapshot.temperature_state
returns the newest event per node, so older replay cannot replace current state.
The same ingestion transaction stores delivery evidence and diagnostics; invalid
types, ranges, states or inconsistent severity reject the payload without a
partial write. Existing HTTP error mapping and MQTT validation/retry apply.
Diagnostic samples use the bounded MQTT RAM outbox, without the durable alert
journal's storage guarantee; capture all samples locally for offline experiments.
Existing HIGH_TEMPERATURE alert/resolution messages still carry CRITICAL severity
and UTC lifecycle timestamps through the existing durable queue.

Actuator report override_reason additionally accepts `temperature_safety` when
confirmed overheating overrides manual OFF. Fault cooling and smoke buzzer
interlocks remain. Threshold command schema is unchanged; median/timing/margin
parameters are configured in firmware Config.h. See ../node/OBJECTIVE4.md.


## Objective 2 durable delivery (schema 10, 19 November 2026)

Transport remains `cems/<node_id>/messages` and HTTP POST `/api/ingest`. Firmware data publishes QoS 0/no retain from a dedicated sender task; LittleFS and application receipts provide alert reliability. The backend sends `{"message_id":"<same ID>","status":"stored"}` on `cems/<node_id>/receipts`, QoS 1/no retain, only after the SQLite transaction commits. This now covers alert, resolution, telemetry and heartbeat envelopes. Identical IDs/payload hashes return another receipt, with one logical record. Conflicting identities or validation failures have no application receipt. Database failures have neither application nor broker acknowledgment; the subscriber disconnects for retry. HTTP callers retain existing 202/400/409/503 semantics. SQLite WAL connections use synchronous=FULL; telemetry receipts confirm durable SQLite outbox handoff, not successful downstream Influx flush.

Migration 010 adds these fields to alert and message_delivery snapshot/history rows:

| Field | Contract |
|---|---|
| clock_quality | `utc` (default), or `unknown` when no trusted UTC was available |
| event_uptime_ms | Optional unsigned 32-bit device uptime in milliseconds; required with unknown clock, wraps with millis; cannot establish cross-reboot UTC |
| simulated | Boolean on the wire, persisted 0/1; default false; synthetic events are not physical evidence |

With utc, existing timezone-explicit event_time validation, skew handling and original event timestamps are unchanged. Unknown-clock envelopes use an epoch placeholder on the wire; the backend uses received_at as a database ordering fallback, preserving unknown-clock metadata. The UI labels UTC/delay unknown instead of presenting that fallback as detection time. A known-time resolution of an unknown-clock episode is ordered no earlier than the fallback onset. Hashes cover original wire fields, including clock metadata; a retransmission must keep those fields unchanged. IDs still require 1–80 ASCII letters/digits/underscores/hyphens; MQTT node identity must match its topic. Firmware fire/power events use priority 1, confirmed heat/humidity priority 2 and routine telemetry priority 3; historical legacy priorities remain valid.

Firmware storage, reserve/full/recovery policy, explicit first-use LittleFS provisioning, simulation and A–G physical validation are documented in [Objective 2](../node/OBJECTIVE2.md). Previously described NVS FIFO transport and QoS 1 firmware publication are superseded. Existing thresholds, telemetry units, actuator contracts and alert review/resolution semantics remain in effect.
# Local MQTT clock bootstrap (19 November 2026)

For the temporary plain-MQTT hotspot setup, a node can obtain the dashboard
laptop's UTC clock without internet access. This is a local NOC clock assumption,
not independently measured UTC accuracy. TLS startup still requires NTP.

Request topic: `cems/<node_id>/time/request`, QoS 0, retain false.
Body: `{"schema_version":1,"node_id":"NODE001","request_id":"<32 lowercase hex boot ID>-<decimal attempt>"}`.
The attempt has 1–10 decimal digits. Only enabled device nodes under enabled
device sites are served. Identity must match the topic; extra fields, malformed
JSON, retained requests, unknown/disabled nodes and unsupported versions are
rejected/logged without a reply. The caller retries after five seconds.

Response topic: `cems/<node_id>/time/response`, QoS 0, retain false. The response
echoes the three request fields and adds integer `epoch_ms` (Unix UTC milliseconds
at response generation). The backend requires a laptop date in 2024–2099.
No clock request/response updates last_seen, stores readings, or creates alerts.
The firmware subscribes before requesting and accepts only a non-retained,
complete JSON reply with version 1, its node ID, current boot/attempt ID, an
integer epoch in range, and a request round trip no longer than 1500 ms. Invalid
or late replies are ignored. It adds half the measured round-trip time and sets
the clock once; subsequent NTP synchronization remains enabled. No persisted
alert timestamp is rewritten. Sensor samples collected before synchronization
remain unpublishable until a fresh timestamped sample is collected.

The clock fallback is enabled only in the existing plain-MQTT mode. This mode
trusts the laptop/broker and hotspot participants; request matching prevents
accidental stale replies, not malicious clock spoofing. Authenticated TLS mode
does not bootstrap over an unauthenticated connection.


### Dashboard freshness and connectivity

Snapshot `node_offline_seconds` (integer seconds, default 15; `NODE_OFFLINE_SECONDS`) is the allowed silence since `node.last_seen`, a server receipt timestamp updated by accepted node messages including heartbeats. The dashboard marks a node offline after this window, on its next 2-second poll. Missing `last_seen` means awaiting connection; an unreachable API means connection unknown. Snapshot `stale_seconds` (default 180; `STALE_SECONDS`) independently limits sensor observation age by `event_time`, so 60-second telemetry does not expire between reports. Older servers omitting `node_offline_seconds` use a 15-second UI fallback.


## Two-level severity compatibility (22 November 2026)

New producers use `WARNING` or `CRITICAL`. Legacy `EMERGENCY` alert severities
and alarm-evaluation decisions remain accepted and are interpreted as `CRITICAL`.
Snapshot, acknowledge and clear responses normalize these fields, with
`original_severity: "EMERGENCY"` / `original_decision: "EMERGENCY"` on affected
records. SQLite retains the original values; existing CHECK constraints remain
for legacy ingestion. No migration, deletion or historical rewrite is needed.
Other unsupported alert severities retain the existing validation error behavior.
Evaluation-to-alert matching compares canonical severity, including mixed
old/new firmware. Message identity hashes still cover the original wire payload;
replaying the same message ID with a changed severity is a conflict.

Temperature `PENDING` diagnostics may now carry `WARNING`; legacy `NONE` remains
valid for that state. `NONE` still means no alert severity for healthy/warmup
status. A latched temperature alarm remains `CRITICAL` even during sensor fault.
No MQTT topic, timestamp, unit, identifier, priority or receipt contract changes.
See ../SEVERITY-REVISION.md for event classification and verification.


## Temperature cooling Warning (22 November 2026)

Temperature diagnostic heartbeats additionally accept `status: RECOVERING` with
`active: true`, `severity: WARNING`, finite raw/filtered °C and the existing fields.
`active` remains the local heat/cooling safety latch, so it does not imply Critical
severity by itself. Other status/active/severity consistency checks are unchanged;
RECOVERING with active=false or CRITICAL severity is rejected. No schema migration
is needed. Old firmware diagnostic states remain valid. See ../TEMPERATURE-RECOVERY.md.


## Five-minute controls and manual smoke reset

Current policy: [MANUAL-OVERRIDES-SMOKE.md](../MANUAL-OVERRIDES-SMOKE.md). Manual fan/buzzer
ON/OFF lasts 300 seconds and leaves alerts unchanged. MQ-2 alarms remain latched
until explicit device-confirmed reset; the dashboard distinguishes Silence (5 min)
from Clear smoke alarm & stop buzzer. Migration 011 adds reset tracking; the
clear API returns `clear_pending: true` while waiting for device confirmation.
See the policy for topic fields, UTC timestamps, identifiers, errors and validation.
