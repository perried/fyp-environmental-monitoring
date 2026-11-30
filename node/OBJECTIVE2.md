# Objective 2 — LittleFS store-and-forward alert delivery

> Physical follow-up: [evaluation/OBJECTIVE2-PHYSICAL.md](evaluation/OBJECTIVE2-PHYSICAL.md) records the subsequent controlled NODE001 experiments and final production restoration. Upload/provisioning limitations stated below refer to the original implementation handoff; consult the follow-up for later device evidence.

Implemented 19 November 2026. Internal ESP32 flash/LittleFS permanently replaces the proposal's microSD storage. No SD hardware or SD library is used. This work builds on the existing ESP-MQTT/SQLite/dashboard implementation and is independent of Objective 4 physical validation.

## Operation

1. Existing DHT22, MQ-2 temporal validation, PC817 power input, thresholds, temperature median/confirmation/hysteresis, calibration and local fan/buzzer decisions remain in their existing modules. Confirmed transitions enter NodeAlerts even when Wi-Fi, MQTT, the backend, or initial NTP are unavailable.
2. NodeAlerts commits the active episodes and pending JSON envelopes to LittleFS **before** making them available for delivery. IDs contain 128 random bits; open/close records have immutable IDs and payloads. Healthy repeated samples do not write flash. A one-time import preserves versions 1–3 of the former NVS journal; the NVS blob is left untouched as recovery evidence. New alerts are stored only in LittleFS.
3. Confirmed fire/smoke and power-loss events are priority 1/CRITICAL. Confirmed high temperature is priority 2/CRITICAL; abnormal humidity is priority 2/WARNING. Routine telemetry is priority 3. Selection chooses the smallest priority number and then append FIFO. Open/close events of an episode share a priority and cannot overtake one another. A new higher-priority event can preempt a lower-priority retry. A packet already in flight cannot be recalled.
4. MessageSender has a one-frame urgent mailbox, an eight-frame live/control queue and a separate 6144-byte FreeRTOS task. The sensor loop copies messages with zero queue wait; only the sender task calls the potentially blocking MQTT publish API. Publication uses QoS 0/no retain, bypassing MQTT's persistent retransmission FIFO. Connection epochs discard queued frames from an old connection. The durable queue, application receipts and immutable identities provide reliable alert delivery. Routine live samples remain best effort and continue at the existing cadence when the durable backlog is drained.
5. Wi-Fi attempts last at most 10 seconds and retry after 5 seconds. ESP-MQTT reconnects every 2 seconds; its existing 20-second network timeout runs outside the sensing loop. Plain TCP mode can deliver unknown-clock alerts before NTP; TLS mode still requires trusted UTC for certificate validation. Broker connection does not imply backend availability: missing application receipts retain and retry the event every 2 seconds, indefinitely. A different selected ID is scheduled immediately after the previous receipt commits its removal.
6. The existing backend validates node/topic identity, IDs, sensor metadata and payloads. SQLite commits event and message_delivery identity in one transaction with WAL and synchronous=FULL. Only after Store.ingest returns does MQTT publish `{"message_id":"...","status":"stored"}` on `cems/<node_id>/receipts` (QoS 1, no retain). Alerts, resolutions, telemetry and heartbeats receive receipts. The firmware also accepts uppercase STORED. Broker PUBACK never removes an event.
7. Identical retransmissions receive another receipt and create no duplicate logical record. A reused ID with a changed payload is rejected. Failed SQLite writes produce neither application receipts nor broker acknowledgments; ingestion reconnects for retry. Invalid payloads produce no application receipt and remain visible as a stuck pending event requiring correction.
8. The firmware removes an event only by committing a new LittleFS checkpoint after a matching application receipt. A lost receipt or interrupted removal replays the same ID; backend deduplication prevents another dashboard alert.

## Storage and limits

The verified ESP32 Arduino 3.3.11 default 4 MiB layout has app0/app1 of 0x140000 bytes and a filesystem partition labelled `spiffs`, offset **0x290000**, size **0x160000** (1.375 MiB). LittleFS uses that existing partition label; no partition resizing is required. Check your actual board/partition selection before flashing. Do not select a different flash layout over a populated filesystem.

There are 32 total pending slots. Routine priority 3 is admitted only below eight occupied slots. Priorities 2/3 may use only the first 16 occupancy slots, reserving at least eight slots against routine traffic for priority 2 and at least 16 slots for priority 1. A committed alert is never evicted to admit another record. At full capacity, new transitions are rejected with diagnostics; the latest real condition retries on subsequent sensor calls, but a condition that recovers before admission can be missed. Finite flash cannot promise indefinite lossless outages. Routine capture is deliberately sparse: while disconnected and UTC-synchronized, one current temperature sample per minute is retained, only below the lower-priority limit. It is not an archival recorder for every five-second reading or every sensor channel.

`AlertJournal.h` defines a versioned, CRC32-checked binary checkpoint container holding active episodes and immutable JSON envelopes. Each event has ID, priority, explicit pending delivery state (1), JSON node/event identity, timestamp/clock metadata and event data. Retry attempts stay in RAM/logs; reboot starts the retry timer afresh without changing IDs. This avoids flash writes for network retries. There are two alternating committed banks, `/alerts0.bin` and `/alerts1.bin`. A temporary file is written, flushed, closed and read back for checksum validation before replacing the **older** bank. The newest committed bank is never deleted during that update. Writes include only occupied entries. On reboot, the newest valid generation wins; an incomplete temp file is ignored. One corrupt bank falls back to the other (possibly replaying an already-stored ID). Both invalid banks, an incompatible schema, failed legacy inspection, or mount failure stop durable publication and preserve evidence. **LittleFS.begin(false)** never formats on mount failure. Local sensing and safety decisions continue.

Flash checkpoints are synchronous, bounded to roughly 24 KiB at maximum occupancy; actual flash-write latency and wear have not been measured. They occur only on event admission or confirmed removal, not unchanged samples or network retries. Power cuts before a checkpoint is committed can lose that uncommitted event; previously committed events are the recovery guarantee. Actual LittleFS/flash behavior still needs physical power-cut testing. Random multiple-bank corruption, worn flash, filesystem exhaustion from unrelated files and lost flash contents require manual recovery.

## Timestamp and receipt contract

The existing topics and node/site inventory mappings are reused. IDs match `[A-Za-z0-9_-]{1,80}`. All ordinary event_time values are timezone-explicit ISO 8601 UTC. Celsius, %RH, smoke 0/1 and existing sensor IDs/units are unchanged. Migration 010 adds `clock_quality` (`utc` by default or `unknown`), optional `event_uptime_ms` (0–4294967295 ms, wraps with millis), and `simulated` (false by default) to alert and message_delivery records.

Cold offline boot cannot establish UTC. Such envelopes contain `clock_quality:"unknown"`, required event_uptime_ms and an epoch placeholder in event_time. The backend stores receipt time as a database ordering fallback while preserving the unknown-clock flag and uptime. The dashboard explicitly shows **UTC unknown**, never a fabricated detection time or zero-second delay. UTC cannot be reconstructed across a reboot without an RTC/reference clock. A subsequent resolution of an unknown-clock episode is ordered no earlier than that episode's fallback time. For synchronized events, original detection times remain unchanged and distinct from received_at. Arrival order is priority/FIFO, not global UTC order. Backend message hashes use the original wire fields, so unknown-clock retries deduplicate safely despite different receipt times.

Existing alert details show event time, NOC receipt time, severity and delivery priority. Added source/unknown-clock labels reuse that panel; list timestamps also mark unknown UTC. Synthetic alerts include a SIMULATED prefix and flag. Existing last_seen/reporting/stale indicators are reused; receiving a backlog does not imply old sensor values are current. No new dashboard architecture is introduced.

## Setup, compile and upload

From `C:\Users\perie\Desktop\FYP`:

```powershell
python -m pip install -r backend/requirements.txt
python backend/server.py --seed
# Open http://127.0.0.1:8765/; run the existing broker from backend/BROKER.md.
```

The server applies migration 010 automatically without deleting historical alerts. Stop an already-running backend before launching the updated service on the same port. Do not run a second standalone ingestion subscriber with the same client ID. Tests use temporary databases and separate loopback brokers, never the live database.

ESP32 Arduino **3.3.11** bundles LittleFS, ESP-MQTT, cJSON and FreeRTOS. Retain the existing DHT sensor library and Adafruit Unified Sensor dependency from node/README.md. No new Arduino library is needed. Keep local Secrets.h private; configure another checkout from Secrets.example.h. The temporary hotspot/TCP configuration is preserved. Use `arduino-cli core install esp32:esp32@3.3.11` only if that core is missing.

```powershell
$cli = "$env:LOCALAPPDATA/Programs/Arduino IDE/resources/app/lib/backend/resources/arduino-cli.exe"
& $cli compile --config-file node/arduino-objective4.yaml --fqbn esp32:esp32:esp32 --build-path node/build-objective2 --build-property "build.extra_flags=-DCEMS_NODE_NUMBER=1" node/EnvironmentalMonitor
& $cli upload --config-file node/arduino-objective4.yaml --fqbn esp32:esp32:esp32 --port COMx --input-dir node/build-objective2 node/EnvironmentalMonitor
& $cli monitor --port COMx --config baudrate=115200
```

Choose the actual port. Compile with CEMS_NODE_NUMBER=2 for room 2 and upload that matching build to its device. Use default partitions/4 MiB flash. Normal sketch upload must not erase all flash or upload a filesystem image over pending records.

An initially blank partition must be explicitly provisioned once. Firmware refuses to format it. The following utility builds an empty image without touching a device:

```powershell
python node/provision_littlefs.py
```

It discovers the installed mklittlefs/esptool under LOCALAPPDATA/Arduino15; explicit `--mklittlefs PATH --esptool PATH` overrides are available. Image generation was executed successfully with the installed mklittlefs 4.0.2. **Only for a confirmed new/empty partition using the layout above**, the following explicit command first backs up all filesystem bytes, then writes an empty filesystem. It destroys pending filesystem records, so do not use it to fix an ordinary mount failure:

```powershell
python node/provision_littlefs.py --port COMx --initialize-empty-filesystem
```

No initialization/upload/power cycle of an ESP32 was performed in this implementation. The filesystem backup/image paths are under node/evaluation/objective2. Incompatible existing SPIFFS contents also require an explicit backup and planned migration; they are never silently erased.

## Safe demonstration and A–G procedure

Compile a development build with:

```powershell
& $cli compile --config-file node/arduino-objective4.yaml --fqbn esp32:esp32:esp32 --build-path node/build-objective2-demo --build-property "build.extra_flags=-DCEMS_NODE_NUMBER=1 -DCEMS_OBJECTIVE2_SIMULATION=1" node/EnvironmentalMonitor
```

Upload that exact build (use --input-dir node/build-objective2-demo). The macro defaults to **0**. With it enabled, send serial characters `1` fire, `2` power loss, `3` high temperature, `4` routine telemetry. Newlines are ignored. These enqueue labelled synthetic envelopes only; they never mutate real sensor state, thresholds or fan/buzzer outputs. Use a separate demonstration node/site/database for measurements: synthetic routine readings enter normal telemetry storage and synthetic alerts remain visible until manually cleared. Do not treat those records as physical sensor evidence. Reflash the normal build afterwards.

| Test | Physical demonstration procedure | Evidence to record |
|---|---|---|
| A Normal | Backend/broker up; send 1. | ID in serial send/receipt log; exactly one database/dashboard alert; queue returns to zero. |
| B Outage | Disable node Wi-Fi or stop the test broker; send 4,3,1,2. Keep real sensing running. | Four new LittleFS entries; no receipts; local sensor/output operation continues. Repeat with broker running but backend stopped to test missing NOC receipts. |
| C Priority | Restore connection and inspect each delivered ID. | Priorities 1,1,2,3, preserving generation FIFO within each priority. Keep no prior MQTT publication in flight when starting the experiment. |
| D Restart | While offline after commits, reset or power-cycle ESP32, then reconnect. | Recovery count/IDs unchanged; all entries receive STORED, queue reaches zero. Keep PC817 mains simulation separate from removal of ESP32 supply. |
| E Latency | Independently timestamp the router/network/broker restoration and each committed SQLite record/receipt. | Confirmed NOC persistence minus network restoration; require every priority-1 event within 60 s for this specified backlog/network. Serial Wi-Fi/MQTT restoration logs help correlate, but MQTT-connected time alone excludes prior connection establishment. |
| F Lost receipt | Use the isolated software experiment below, which drops the first application receipt after commit. A device test can temporarily block only receipt delivery on an isolated test broker. | Same message ID repeats, one alert/message_delivery row, another STORED receipt. |
| G Recovery/full | Fill eight routine and eight priority-2 slots, then admit 16 priority-1 events; try another event. Reset during write/removal on a disposable test device/image. | No committed event evicted; reserve/full diagnostics; verified bank recovery or fail-closed preservation. Reconcile generated IDs with commits/receipts. |

Do not use real fire, unsafe gas concentrations or exposed mains to demonstrate delivery. Real sensor and actuator validation remains a separate experiment.

## Reproduce software validation and measurements

```powershell
# Existing test-only Zig compiler; install only if absent (not a runtime dependency).
python -m pip install --target node/tests/.toolchain ziglang==0.17.1
python node/tests/evaluate_objective2.py
python -m unittest discover -s backend/tests -v
node --test frontend/tests/live.test.cjs frontend/tests/workspace.test.cjs
node --test node/tests/temperature.test.cjs node/tests/evaluate.test.cjs
```

Set ZIG_EXE to use another installed Zig. Mosquitto is found in PATH or the existing Windows installation. The evaluator rebuilds the actual production queue C++ with mocked Arduino/LittleFS calls, executes priority/FIFO/restart/full/interrupted-write scenarios, then stops/restores an isolated real broker and delivers its emitted JSON through the actual MQTT subscriber and SQLite store. It deliberately drops one post-commit receipt and retransmits the identical ID. Temporary broker/database resources are cleaned up. `--skip-build` is available only when intentionally reusing a compiled harness.

Generated/stored/unique receipt counts, delivery success, retry count, queue occupancy/capacity, priority correctness, host recovery and each reconnection-to-receipt latency are recorded in `evaluation/objective2/results.json` and `Report.md`. Delivery success = unique acknowledged alerts / generated alerts × 100. Recovery latency = confirmed NOC persistence time − externally observed connectivity restoration time. The software evaluator uses receipt time as a conservative upper bound on persistence and broker listening time as its restoration reference. Firmware logs generated/admitted/acknowledged/rejected counters, occupancy, retries, Wi-Fi/MQTT restoration and matched receipt elapsed time. Counters are boot-local instrumentation, not a lifetime audit; use immutable IDs and database/test manifests to reconcile across restarts, rejection, or failed writes rather than dividing unrelated boot counters.

See evaluation/objective2/Report.md and evaluation/OBJECTIVE2-VALIDATION.md for actual observed results and limits. Physical success/latency, flash wear, sensor-loop jitter during checkpoint writes, power interruption recovery and radio/TLS timing remain unverified.

## File inventory

- EnvironmentalMonitor/AlertJournal.h: versioned two-bank checkpoint, CRC and stable priority selection.
- EnvironmentalMonitor/NodeAlerts.cpp/.h: LittleFS queue, active episodes, NVS import, reserve/full behavior, receipts, safe serial simulation and counters.
- EnvironmentalMonitor/MessageSender.cpp/.h: dedicated bounded sender and connection-epoch discard.
- EnvironmentalMonitor/Telemetry.cpp: priority drain, receipt handling, retry timing, sparse offline routine capture, sender integration and instrumentation.
- EnvironmentalMonitor/Config.h, NodeNetwork.cpp: disabled-by-default simulation and bounded reconnect timing.
- ../backend/migrations/010_store_forward.sql, store.py, mqtt_ingest.py: transport metadata, FULL-synchronous persistence and receipts for every stored type.
- ../frontend/live.js, app.js, index.html: existing-panel source/unknown-time labels and controller cache version.
- ../backend/tests/test_objective2.py, test_backend.py, ../frontend/tests/live.test.cjs: failure/receipt/dedup regression cases and migration fixtures.
- tests/objective2_runner.cpp, tests/objective2_sender_runner.cpp, tests/objective2-host/: actual firmware host adapters/fault tests.
- tests/evaluate_objective2.py, provision_littlefs.py: repeatable isolated experiment and explicit first-use provisioning.
- This guide, MQTT.md, README.md, ../backend/API.md, ../backend/README.md, ../frontend/README.md and evaluation/: contract, setup and observed validation.
