# CEMS two-level alert severity — 22 November 2026

The supervisor revision supersedes the proposal's three severity categories.
Operational alert severities are **WARNING** and **CRITICAL**. Delivery priority
remains an independent number; severity does not determine queue ordering.

## Inspection and implementation

Physical event classification occurs in `node/EnvironmentalMonitor/NodeAlerts.cpp`.
The existing temperature median/temporal filter, MQ-2 stabilization and validation,
PC817 confirmation, humidity timing, calibrated thresholds, pins and local fan/buzzer
logic are retained. No second sensor is required for Critical classification.
`Telemetry.cpp` passes the existing temperature pending state to alert generation
and reports Warning in pending-temperature diagnostic heartbeats.

`backend/store.py` validates MQTT/HTTP envelopes, durably stores alerts and delivery
identities in SQLite, and supplies dashboard snapshots and acknowledgment/clear
responses. The MQTT topics, producer IDs, units, timestamps and error contracts are
unchanged. The backend does not reclassify physical readings or invent sensor rules.

`frontend/live.js` renders stored records; `dashboard.js` and `workspace.js` support
the separate sample mode. Both modes now offer only Critical and Warning categories.
Critical is red (#b91c1c); Warning is amber. Counts come from actual unresolved
records in connected mode and generated event records in sample mode. Active and
acknowledged unresolved alerts sort Critical first, then oldest event first.
Site history remains available, with its existing newest-first ordering and loaded
history limits. SITE001/SITE002 navigation and site-specific state are preserved.

## Event mapping

| Condition | Severity | Existing delivery priority |
|---|---|---:|
| Confirmed PC817 mains loss | Critical | 1 |
| Validated MQ-2 gas/smoke after stabilization | Critical | 1 |
| Temperature above existing limit, validation pending | Warning | 2 |
| Temperature confirmed by existing median-5 and continuous validation | Critical | 2 |
| Validated humidity outside configured range | Warning | 2 |
| Temperature sensor fault diagnostic, no active confirmed heat | Warning | 3 (heartbeat) |
| Sensor fault while confirmed heat is latched | Critical retained | Heat alert remains priority 2 |
| Healthy/warming temperature diagnostics | NONE (no alert severity) | 3 (heartbeat) |
| MQ-2 warm-up or invalid smoke sample | No new smoke alert | Unchanged |
| Routine telemetry | No alert severity | 3 |

There is only one configured temperature activation threshold in the current
physical implementation (default 27 °C, remotely configurable), rather than separate
moderate/dangerous temperature thresholds. Warning uses its existing pending stage;
Critical uses its existing 10-second confirmation. No additional temperature
threshold is invented. Pending Warning escalates by resolving its episode and
opening a Critical episode through the existing transition mechanism. A latched
Critical cannot downgrade to Warning; existing healthy clearance resolves it.
Warning persistence restores only a Warning episode after reboot, not the local
active heat flag, so it cannot newly activate the fan. Fault diagnostics retain their
existing reporting path rather than creating a new stream of fault alerts.

No automatic low-battery alarm threshold/producer exists in the current firmware.
Battery telemetry is retained; no battery calibration or threshold is invented.
Low-battery or other non-immediate conditions should use Warning when a validated
producer is introduced. The current revision does not add new sensor algorithms.

## Compatibility and delivery preservation

Legacy `EMERGENCY` values are accepted only as a compatibility spelling of Critical.
Original alert/evaluation values remain in SQLite, including incoming legacy data.
API records return `severity: CRITICAL` with `original_severity: EMERGENCY`, or
`decision: CRITICAL` with `original_decision: EMERGENCY`. Evaluation matching compares
canonical severity, so old/new producers can reference the same historical alert.
Acknowledgment and manual clearance return the same normalized representation.
The dashboard also normalizes cached legacy records before rendering history or
active lists. It never exposes Emergency as a badge, filter or counter category.

No destructive migration is needed. Existing database CHECK constraints retain the
legacy spelling intentionally; original event IDs, messages, timestamps, lifecycle,
priorities and wire payload hashes survive. Retransmission hashes cover original
wire values: changing a queued message's severity while retaining its ID remains
a conflict, preventing accidental duplicate/identity corruption.

Current store-and-forward uses **LittleFS on internal ESP32 flash**, which replaced
the earlier SD-card design. Existing committed legacy queue payloads are sent
unchanged. New smoke/power alerts transmit Critical at priority 1; heat/humidity
remain priority 2 and routine telemetry priority 3. Queue reserve, FIFO within each
priority, preemption, persistence, retry, acknowledgment and deduplication are
unchanged. Local actuators never depend on the public severity text.

## Files changed

- Firmware: `node/EnvironmentalMonitor/NodeAlerts.cpp`, `NodeAlerts.h`, `Telemetry.cpp`.
- Backend: `backend/store.py`, `sample_data.py`, `simulate_node.py`.
- Dashboard: `frontend/live.js`, `dashboard.js`, `workspace.js`, `dashboard.css`, `index.html`.
- Tests: `backend/tests/test_severity.py`, `frontend/tests/live.test.cjs`,
  `frontend/tests/workspace.test.cjs`, `node/tests/objective2_runner.cpp`.
- Evaluation runner: `node/tests/evaluate_objective2.py` adds an output-directory
  argument so this run does not overwrite earlier Objective 2 evidence.
- Documentation: this report, `backend/API.md`, `frontend/DESIGN.md`,
  `frontend/README.md`, `node/README.md`, `node/MQTT.md`, `node/OBJECTIVE2.md`,
  `node/OBJECTIVE4.md`.
- New software delivery evidence: `node/evaluation/severity-20261122/`.

## Verification and deployment

- Backend suite: 71 passed (including four new compatibility tests).
- Dashboard controller/sample tests: 37 passed, including legacy history mapping,
  two-category counters, Critical event-time ordering, filtering and site navigation.
- Temperature/replay tests: 10 passed; production median, timing, hysteresis,
  invalid reads and output interlocks remain covered.
- Production queue host harness: 18 scenario groups passed, including Warning to
  Critical escalation, Warning reboot state, MQ-2/power Critical at priority 1,
  humidity Warning, reserve/full behavior and 1,790 short-write cut points.
- Production MQ-2 host harness: warm-up, fresh confirmation, clearance, faults,
  restart and millis rollover passed.
- Isolated real MQTT/SQLite experiment: 4/4 receipts, order **1, 1, 2, 3**, one
  deliberately lost receipt recovered by retry, zero duplicate logical alerts;
  sender host harness passed four scenario groups. Evidence is in the new directory.
- NODE001 ESP32 Arduino build passed: 1,210,245 bytes program storage (92%),
  120,132 bytes global RAM (36%). Subsequent NODE001 deployment is recorded below.
  NODE002 subsequently passed its matching build with the same storage/RAM usage
  and was deployed as recorded in the final section.
- Browser visual checking was blocked by the browser tool policy rejecting local file URLs.
  Desktop/mobile layout is unverified; JavaScript interaction tests passed.
- The backend suite emitted Paho socket ResourceWarnings but had no test failures.
- No physical mains-loss, gas/smoke, heating or radio-recovery experiment was performed.

Commands from the project root:

```powershell
python -m unittest discover -s backend/tests -q
node --test frontend/tests/*.test.cjs
node --test node/tests/temperature.test.cjs node/tests/evaluate.test.cjs
python node/tests/evaluate_objective2.py --output node/evaluation/severity-20261122

$env:ZIG_GLOBAL_CACHE_DIR = "$PWD/node/tests/.cache/global"
$env:ZIG_LOCAL_CACHE_DIR = "$PWD/node/tests/.cache/local"
& node/tests/.toolchain/ziglang/zig.exe c++ -std=c++17 -I node/tests/mq2-host node/tests/mq2_warmup_test.cpp -o node/tests/mq2_warmup_test.exe -O1
& node/tests/mq2_warmup_test.exe

$cli = 'C:/Users/perie/AppData/Local/Programs/Arduino IDE/resources/app/lib/backend/resources/arduino-cli.exe'
& $cli compile --config-file node/arduino-objective4.yaml --fqbn esp32:esp32:esp32 --build-path node/build-severity-node1 --build-property 'build.extra_flags=-DCEMS_NODE_NUMBER=1' node/EnvironmentalMonitor
```

The updated firmware must be reflashed to make devices originate Critical rather
than Emergency and generate pending-temperature Warnings. Both NODE001 and NODE002
have subsequently been updated as recorded below. No historical production rows
were rewritten.

## NODE001 deployment follow-up — 22 November 2026

The user connected NODE001 on COM4 and performed the required manual BOOT/EN steps.
A complete 4 MiB backup was saved before any write. The existing partition table
matched the build. Only the application at 0x10000 was updated; no erase-all,
filesystem image, bootloader or partition-table upload was performed.

The application upload and full-flash readback ran in one serial session using
`node/tests/deploy_severity_node001.py` and the installed Espressif Python environment.
Readback matched the exact expected 4 MiB image, including erased padding of the
application's final sector. Every byte outside that application erase range matched
the pre-update backup, including NVS settings and LittleFS buffered messages.
The verified device MAC was 1c:c3:ab:c2:7d:d8.

The running backend was separately backed up and restarted to load the compatibility
mapping. A historical power-loss alert now returns Critical with original_severity
Emergency. All 119 pre-existing alert records retained their immutable event fields.
At that stage NODE002 remained on its existing firmware and continued reporting;
its subsequent update is recorded below.

After reboot, NODE001 resumed advancing real dashboard readings. Serial diagnostics
showed MQ-2 WARMING_UP followed by NORMAL after its unchanged 60-second stabilization;
the durable queue reported available=1, queue=0. No gas/smoke stimulus, temperature
ramp or mains-input transition was introduced. This is deployment/startup evidence,
not a repeat of all physical hazard acceptance scenarios.

Evidence, logs, backups and readback verification are under
`node/evaluation/severity-20261122/node001-deployment/`. Initial failed connection
and helper attempts did not write flash; the successful upload and full readback
are in `upload-and-readback-retry.log` and `deployment-verification.json`.

## NODE002 deployment follow-up — 22 November 2026

The user then connected NODE002 on COM4, confirmed by live serial output and
its distinct MAC b0:cb:d8:c9:cd:14. Its matching build used CEMS_NODE_NUMBER=2 and
passed with 1,210,245 bytes program storage (92%) and 120,132 bytes global RAM (36%).
The user performed BOOT/EN after automatic download mode failed before any write.

The complete 4 MiB pre-update flash was saved. A pre-write guard initially assumed
the alternate boot entry was blank; inspection instead confirmed that the complete
boot-selection data exactly matched Arduino's default boot_app0.bin. The corrected
helper re-read and matched the entire device against the preserved backup before
writing. No boot metadata was changed. Only the application at 0x10000 was uploaded.

Full post-upload readback matched the expected application image and sector padding.
Every byte outside the application erase range was identical to the original backup,
including NVS calibration/settings, boot data, partition table and LittleFS queue.
The device was rebooted only after this verification passed.

`node/tests/deploy_severity_node002.py` records the guarded backup/update/readback
workflow. Evidence is under `node/evaluation/severity-20261122/node002-deployment/`,
especially `deployment-verification.json` and `upload-readback-verified-retry.log`.

After reboot, real NODE002 readings advanced in the dashboard. MQ-2 startup showed
WARMING_UP followed by READY with its unchanged 60-second interval. The durable
queue reported queue=0, available=1; Wi-Fi, UTC and broker were ready. Both NODE001
and NODE002 were reporting, with their original 28.5 °C and 40–55% RH site settings.
All 122 alerts loaded in the pre-update dashboard snapshot retained their immutable
event fields. No new NODE002 smoke alert was observed during startup.
No gas/smoke stimulus, temperature ramp or mains-input transition was performed.

## Later dashboard policy — humidity display only

The user subsequently requested humidity readings without humidity-driven alerts
or Abnormal status. The dashboard now excludes humidity from site health, unknown
condition counts, active alert lists/counters/filters, site alert timelines and the
sample condition chart. Its neutral reading is labelled Display only, and the
overview humidity card counts reporting sites. Raw sensor-value trends remain.
Humidity range inputs were subsequently removed from Manage site; temperature saves preserve the stored humidity fields internally.

This later dashboard policy supersedes humidity's operational Warning presentation
in the earlier mapping above. Deployed firmware and backend protocol behavior are
unchanged: existing humidity envelopes are still retained and acknowledged, keeping
history and delivery/replay compatibility intact, but do not appear as operational
dashboard alerts. No reflash, threshold change or database clearance is required.

All 40 frontend tests passed. A controller check using the live API confirmed SITE002
Within limits with humidity 64.9% RH; seven stored humidity records remained available
in the source data and were excluded from operational alert views. See
`frontend/tests/humidity-display-live-check.json` and `frontend/README.md`.

## Later temperature recovery revision

The user subsequently added Critical → Warning during cooling. The earlier
no-downgrade rule above is superseded by [TEMPERATURE-RECOVERY.md](TEMPERATURE-RECOVERY.md),
which records the current thresholds, safety latch, tests and deployment evidence.

Manage site follow-up: humidity reference inputs have been removed from live and sample forms. Only temperature is editable; existing humidity values are preserved in saves for API compatibility. All 43 frontend tests passed.


## Five-minute controls and manual smoke reset

Current policy: [MANUAL-OVERRIDES-SMOKE.md](MANUAL-OVERRIDES-SMOKE.md). Manual fan/buzzer
ON/OFF lasts 300 seconds and leaves alerts unchanged. MQ-2 alarms remain latched
until explicit device-confirmed reset; the dashboard distinguishes Silence (5 min)
from Clear smoke alarm & stop buzzer. Migration 011 adds reset tracking; the
clear API returns `clear_pending: true` while waiting for device confirmation.
See the policy for topic fields, UTC timestamps, identifiers, errors and validation.
