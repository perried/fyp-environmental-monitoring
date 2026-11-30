# Persistent settings, five-minute overrides and latched MQ-2 alarms

22 November 2026. This policy supersedes the earlier ten-minute/interlocked
manual-output behavior and automatic smoke-alert recovery.

## Threshold storage

Applied settings are already stored on the ESP32 in Preferences/NVS, namespace
`cems-config`, key `settings`. The blob contains the revision, temperature limit
and retained humidity fields. The node reads it at startup before applying new
commands. A newer revision is acknowledged only after its NVS write succeeds.
Replaying the same revision/values acknowledges without another flash write;
conflicting or stale revisions are rejected. This implementation is unchanged.

The backend also stores the requested site settings and republishes the retained
configuration every five seconds. Offline nodes continue using their last saved
settings, then receive newer settings after reconnection. A dashboard save alone
does not establish device persistence; Applied on device confirms that step.
Configuration NVS is separate from the LittleFS store-and-forward message queue,
although both use the ESP32's internal flash. Normal power loss does not erase either.

## Manual output controls

Manual fan/buzzer ON and OFF now take precedence over automatic demand for
**300 seconds**, then return to AUTO. Changing an output never acknowledges or
clears an alert. The previous symptom came from hardcoded safety-OR/interlock
logic that forced outputs back on even while a valid OFF command was active.

Automatic fan demand still follows the temperature heat latch, recovery Warning
and sensor-fault policy. Automatic buzzer demand follows the persistent smoke latch.
During a valid explicit manual override, outputs follow that command. After expiry,
AUTO resumes the current alarm demand. For a still-latched smoke alarm this sounds
the buzzer again. Buzzer OFF is labelled Silence (5 min) on the dashboard.

Commands retain the existing NVS persistence and revision identity. Server UTC
expiry and a 300,000 ms monotonic timer bound the lease. Duplicate messages do not
extend it; reboot does not renew its absolute expiry. Without valid UTC, outputs
use AUTO. Actuator reports distinguish manual_override and smoke_silenced from
automatic temperature/fault/smoke demand. Reported output is commanded GPIO state,
not measured physical operation.

## MQ-2 manual-reset policy

The existing 60-second startup stabilization, electrical validation, gas threshold,
three-second detection validation and clear threshold/hysteresis are unchanged.
Sensor detection may recover, but a confirmed smoke alarm now latches separately
in NVS (`cems-smoke/state`) and the existing priority-1 alert journal. Clear readings,
faults, communication loss and reboot do not clear it. A full message queue cannot
silence the in-memory/NVS latch. Storage failures retain the existing fail-safe
behavior and diagnostics; two failing storage mechanisms cannot guarantee recovery.

| Operator action | Buzzer | Alert |
|---|---|---|
| Acknowledge | Unchanged | Remains unresolved; review recorded |
| Buzzer Silence (5 min) | Off for the manual lease, then AUTO | Remains latched |
| Clear smoke alarm & stop buzzer | AUTO/Off after the node validates and resets | Resolved only after device evidence |

Manual reset requires fresh, electrically valid MQ-2 samples above the **existing
4.5 Rs/Ro clear threshold** for its **existing three-second clear period**, with
warm-up complete, no fault and no current confirmed detection. A fresh gas candidate
or stale sampling window is not evidence of safe air. Reset is rejected while
these conditions are unmet; a rejection does not become an automatic later reset.
The operator can submit a new request after inspection and safe readings.

The device cancels the buzzer manual lease before clearing the smoke latch, so a
manual ON command cannot keep the buzzer sounding after a successful reset.
The backend records the clearance reason and schedules AUTO with a new actuator
revision after confirmed reset. Other actuators/alarms are unaffected.

The dashboard shows Alarm latched / Sensor clear · manual clear required when
the raw detector has recovered but the alarm has not been reset. Smoke remains in
Critical counts/site health until reset. Pending, rejected and expired requests
are visible. No production rows are deleted.

## Reset protocol and compatibility

Existing `POST /api/alerts/<alert_id>/clear` with a 3–500 character reason queues a
device reset for an unresolved canonical `SMOKE` alert. It returns the existing
alert plus `clear_pending: true`; it does not immediately resolve it. Other alert
types retain their existing manual-clear semantics.

The backend stores the request in additive migration 011 (`smoke_reset`), retaining
all existing data. Current schema version is 11. Enabled physical nodes receive:

```json
{"schema_version":1,"node_id":"NODE001","revision":1,"alert_id":"A-example","expires_at":1795350000}
```

Topic `cems/<node_id>/smoke/reset/set`, retained QoS 1; expiry is integer Unix UTC
seconds, five minutes after the request. Node ID matches its topic and local node.
Revision is an integer 1–2147483647; alert IDs retain the existing ASCII identifier
format. Target IDs prevent stale resets from clearing a newer smoke episode.

The device responds on `cems/<node_id>/smoke/reset/ack`, non-retained QoS 1:

```json
{"schema_version":1,"node_id":"NODE001","revision":1,"alert_id":"A-example","status":"applied","error":"","event_time":"2026-11-22T12:00:00Z"}
```

`event_time` is timezone-explicit node UTC at execution. The backend checks node,
revision, alert identity and confirmation time against its request and two-second
clock tolerance. Errors include smoke_not_clear, alert_not_active, reset_expired,
clock_unavailable, storage_failed, reset_interrupted, stale_revision and
revision_conflict. Rejections stop retry until a new operator request, except
revision reconciliation, which preserves the original expiry. Matching responses
clear that retained request; stale responses cannot clear a newer request.

The node persists reset outcomes in `cems-reset/result`. Duplicate requests replay
the outcome without repeating the action. Interrupted requests fail closed unless
the smoke journal/NVS reset marker proves completion. The durable priority-1 smoke
resolution contains `manual_reset: true`; a matching operator request is required
to accept it as clearance. This evidence can commit before a separate reset ack,
avoiding a dependency deadlock with store-and-forward receipts.

Legacy automatic smoke resolutions are durably recorded/receipted for queue drain
but do not resolve the alarm. A historical event already cleared locally by older
firmware can be explicitly confirmed safe by the new reset path without reusing a
previous `-close` message ID. Legacy Emergency severity normalization is unchanged.
Priority, FIFO, message hashes, receipt/retry/deduplication and sensor units remain.

## Verification

- 80 backend tests passed; 46 frontend tests passed.
- Production C++ settings tests: reboot persistence, no replay writes, conflicts,
  failed-write preservation.
- Production C++ actuator tests: OFF during automatic alarms, five-minute expiry,
  idempotent replay, fault/manual ON, persisted expiry and buzzer lease cancellation.
- Production C++ reset tests: unsafe/warm-up rejection, interrupted/expired reset,
  missing UTC, stale target/replay, buzzer-storage failure and legacy orphan handling.
- Production MQ-2 tests: startup suppression, unchanged detection/recovery, fault,
  rollover, fresh three-second clear proof and stale/candidate rejection.
- 22 production queue scenario groups, including latched smoke/NVS reboot, manual
  reset marker, queue-full persistence and 1,790 interrupted-write boundaries.
- Isolated real MQTT/SQLite test used production C++ wire envelopes: automatic
  smoke closure ignored, unsafe reset retained alarm, explicit reset cleared it,
  buzzer AUTO restored, duplicate replay produced zero duplicate alerts. Node reset
  acknowledgments were simulated; no physical ESP32 outputs were used in that test.

```powershell
python -m unittest discover -s backend/tests -q
node --test frontend/tests/*.test.cjs
python node/tests/evaluate_manual_smoke.py
python node/tests/build_manual_smoke.py --node 1
python node/tests/build_manual_smoke.py --node 2
```

Firmware source hashes accompany each final build. Deployment preserves complete
pre-update flash backups and verifies all 4 MiB before reboot. Updated firmware is
required for the physical latch and output behavior; backend/UI changes alone do
not change an old node. Deployment and hardware observations are recorded below.

## Deployment � 23 November 2026

Both final node-specific builds match their recorded source hashes and contain
1,214,896-byte application images. NODE001 (COM4) and NODE002 (COM5) were identified
by serial output and their previously verified MAC addresses before writing.
Each full 4 MiB pre-update backup was saved; only app0 at 0x10000 was replaced.
Full 4 MiB readback matched the expected application/erase padding, and every byte
outside that application erase range was unchanged (including NVS and LittleFS).
See `node/evaluation/manual-smoke-20261122/node001/` and `node002/` for backups,
deployment-verification.json and startup serial/observations.

The stopped backend was started after a raw SQLite backup, migrated schema 10 to
11, and retained all 163 pre-existing immutable alert records and both sites'
settings (28.5 C, retained humidity references 40/55). The existing hotspot broker
was restored once Windows mobile hotspot was enabled. Both nodes then reported
fresh telemetry, healthy MQ-2 readings after warm-up and clear smoke latches.
Both currently report mains power LOST; that separate alert remains unchanged.

A brief live ON -> OFF -> AUTO command check passed for both fan and buzzer on
both nodes, with matching applied revisions and 300-second requested leases.
All four controls were left and confirmed in AUTO. This checks the operational
HTTP/MQTT/device acknowledgment path and commanded GPIO states; it does not measure
physical fan motion or buzzer sound. Automatic-demand OFF and lease expiry were
verified in production-module host tests. No smoke/gas was introduced and no
synthetic smoke alert was inserted in the production database. A controlled physical
smoke challenge, physical output observation and hardware power-cut reset validation
remain outside the evidence collected here.

Desktop and 390x844 mobile controls were visually checked without horizontal
overflow. Screenshots and `live-control-check.json`, `rollout-result.json`,
`final-live-snapshot.json` are in the same evaluation directory.
