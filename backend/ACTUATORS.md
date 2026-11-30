# Dashboard actuator control

Site details offers Automatic, Turn on and Turn off for the fan and buzzer on
each enabled node. This extends the project's local-actuator event model with
remote commands. Commands do not acknowledge or clear alerts.

Manual modes last **300 seconds (five minutes)** from the request, then return
to automatic. Explicit manual ON/OFF takes precedence during this lease, including
when an alarm is active. Automatic fan demand follows confirmed temperature/fault
cooling; automatic buzzer demand follows the persistent MQ-2 alarm latch.
Silence (5 min) stops the buzzer temporarily without clearing the alert. A separate
manual smoke reset clears the event and stops the buzzer only after device-confirmed
safe readings. See [the current policy](../MANUAL-OVERRIDES-SMOKE.md) for the
reset protocol, persistence, validation evidence and deployment status.

## Contract (schema 8)

Migration 008 adds `actuator_control`, keyed by `node_id,actuator`. Identifiers
use the existing ASCII ID format. Actuators are `fan` and `buzzer`; modes are
`AUTO`, `ON`, `OFF`. Each API request allocates a per-actuator integer `revision`
(1..2147483647), server UTC `requested_at`, and integer Unix UTC seconds
`expires_at` (zero for AUTO). `applied_revision` stays behind until confirmed.

The existing worker publishes retained QoS 1 commands every five seconds on
`cems/<node_id>/actuators/<actuator>/set` with these fields:

```json
{"schema_version":1,"node_id":"NODE001","actuator":"fan","revision":1,"mode":"ON","expires_at":1793095200}
```

The example illustrates format; the server assigns actual expiry when clicked.
Disabled/sample nodes receive no new commands. Disabling a node does not revoke
a retained command already delivered; its lease still applies. To cancel an
override immediately, request Automatic and wait for confirmation before
deactivating. Offline delivery cannot confirm cancellation.

Nodes validate identity/version/revision/mode/expiry and persist accepted
commands in NVS. Replays neither extend leases nor repeat flash writes.
Absolute UTC expiry plus a five-minute monotonic timer bound manual operation.
Without synchronized UTC, control is automatic. Expired retained commands cannot
start a new lease. On reboot a valid persisted lease can resume after clock
synchronization, within its original expiry. Network loss leaves a valid lease
running until expiry; sensing, protection and alerts continue locally.

After writing outputs, nodes publish non-retained QoS 1 reports on changes and
every ten seconds to `cems/<node_id>/actuators/<actuator>/ack`:

```json
{"schema_version":1,"node_id":"NODE001","actuator":"buzzer","revision":2,"mode":"OFF","expires_at":1793095200,"status":"applied","output_on":false,"effective_mode":"OFF","override_reason":"smoke_silenced","error":"","event_time":"2026-10-27T08:00:00Z"}
```

`mode` and `expires_at` must match the revision. `output_on` is boolean commanded
GPIO state, not physical feedback. `effective_mode` is AUTO/ON/OFF after lease/clock evaluation; `override_reason` is empty, `expired`, `temperature_safety`, `sensor_fault`, `smoke_alarm`
, `manual_override`, `smoke_silenced` or `clock_unavailable`. Applied means processed; expiry can change
the output. `event_time` is node ISO 8601 UTC, normalized to microseconds.
Timestamps over two seconds ahead are rejected. Older observations cannot
replace newer observations for the same revision. Rejected reports use
`status: rejected` and `error`, e.g. `storage_failed`, `invalid_command`,
`stale_revision`, `revision_conflict`. Invalid identity/revision is ignored.

For a rejection matching the current desired revision, the backend advances
one revision on `stale_revision` or `revision_conflict` and retries through the
normal five-second publisher. This recovers when device NVS is ahead of a
restored database or a device is reused. Mode, `requested_at` and `expires_at`
remain unchanged: recovery never renews a manual lease. Duplicate/delayed
reports cannot advance a newer revision. Other rejections remain errors.
The rejection stays visible until a matching applied report arrives. At
2147483647 recovery stops and retains the error; revisions never wrap.

Snapshot `actuator_control` exposes desired state, `applied_revision`, server
receipt UTC `reported_at`, node UTC `observed_at`, `output_on`, `effective_mode`,
`override_reason` and `last_error`. Reports become stale after 30 seconds or
when node connectivity is stale; stale output is Unknown. Confirmed changes
create `actuator_event` records at node event time; identical reports do not
duplicate them. Validation errors are logged; storage failures retain the
existing retry-without-acknowledgment behavior.

Authenticated brokers need node read access to its own `/set` topics and write
access to its own `/ack` topics; backend rights are reversed. Credentials and
broker security configuration are unchanged by this feature.

## Verification and rollout

```powershell
python -m unittest discover -s backend/tests
node --test frontend/tests/*.test.cjs
```

Transport tests use a separate loopback broker/database and never operate the
live node. See `../MANUAL-OVERRIDES-SMOKE.md` for current build/upload evidence and
`node/README.md` for Arduino commands. Old firmware cannot act on these topics.
After upload verify each actuator's ON/OFF/AUTO, matching revision reports,
physical fan/buzzer operation and driver polarity (fan GPIO32, buzzer GPIO33),
sensor-fault cooling, smoke protection, expiry, reboot and reconnect behavior.
Compilation and simulated acknowledgments do not verify physical operation.
