# Objective 4 — single DHT22 false alarm suppression

The current task supersedes the proposal's redundant temperature sensors and
60-second temperature confirmation. Each equipment room has one DHT22. The
existing ESP32 Arduino sketch, GPIO26 sensor, GPIO32 fan, MQ-2, MQTT topics,
remote threshold settings and durable alert queue are reused.

## Decision logic and configuration

`TemperatureAlarm.h` is the shared firmware/replay implementation. It has no
network or clock dependency and uses a five-float circular buffer, a five-float
sorting scratch array and unsigned elapsed `millis()` arithmetic.

| Parameter | Default | Configuration |
|---|---:|---|
| Sampling interval | 2000 ms | Config::temperatureIntervalMs |
| Median window | 5 valid samples | Fixed Objective 4 requirement |
| Activation threshold | 27 °C | Existing persisted RemoteSettings::temperature(), dashboard site settings |
| Confirmation | 10000 ms | Config::temperatureAlertConfirmMs |
| Hysteresis margin | 1 °C | Config::temperatureHysteresisC |
| Recovery confirmation | 10000 ms | Config::temperatureAlertClearMs |
| Fan on sensor fault | true | Config::fanOnSensorFault |

Five fresh valid samples are required before alarm/recovery timing. A finite
DHT22 value in [-40,80] °C is valid; NAN, infinity and out-of-range values are
faults. Humidity retains its separate [0,100] %RH validation.

1. Sort a copy of the rolling valid samples and calculate their median.
2. While inactive, filtered temperature **strictly above** the configured limit
   starts confirmation and a WARNING alert. Ten continuous seconds confirms a CRITICAL alarm.
   A filtered value at or below the limit interrupts confirmation.
3. While active, filtered temperature at or below the limit displays a cooling
   WARNING; above the limit it displays CRITICAL. Keep the cooling safety latch
   through both states. Recover fully only after ten continuous seconds at or below
   `limit - margin` (default 26 °C). Reheating while latched restores Critical.
4. Invalid reads interrupt both timers and require a fresh window; they never
   clear an active alarm. A sampling gap greater than 4 seconds also discards
   old evidence. Threshold changes restart timing without clearing an alarm.
5. AUTO fan follows the latched alarm. Manual ON remains available; confirmed
   heat or fault cooling supplies automatic demand; the later five-minute manual policy allows explicit OFF during its lease. Buzzer control still follows
   independent MQ-2 smoke confirmation; temperature filtering does not delay it.

The initial sensor fault enables the existing cooling fail-safe until the first
valid sample. Normal startup/fault recovery shows WARMUP until five valid
samples exist. At 2-second sampling, a healthy, previously warmed sensor's step
hazard typically confirms in 14–16 seconds from actual crossing; cold startup
can require about 18–20 seconds. These bounds assume timely valid samples.
An unavailable/stuck sensor cannot guarantee detection within 30 seconds.

Local fan decisions run before UTC synchronization and during Wi-Fi/MQTT loss.
The existing NVS journal restores a previously persisted active alarm at boot.
Its bounded queue, UTC requirement and storage failures still limit which
offline transitions can be recorded; this is not an unlimited sensor recorder.
No upload is performed by the implementation or tests.

## Dashboard and storage

The existing site page adds Temperature alarm processing with measured and
filtered °C, normal/warmup/pending/confirmed/fault state, independent active
alarm flag, severity, commanded fan output and latest alarm timestamp. Stale
reports are labelled last known. Confirmation is shown explicitly and excluded
from the within-limits total until complete. Fleet classification uses confirmed device
state when available; legacy devices retain their previous raw classification.
Existing alert acknowledgment and manual clearance remain independent of local
recovery. GPIO output reports do not measure physical airflow.

Backend migration 009 adds diagnostic history without replacing raw telemetry,
Influx history or alert tables. Run the updated backend before connecting the
new firmware. See `../backend/API.md` for the additive heartbeat contract.

## Repeatable evaluation

Install the test-only compiler locally; it is not a firmware/runtime dependency:

```powershell
python -m pip install --target node/tests/.toolchain ziglang==0.17.1
node --test node/tests/temperature.test.cjs node/tests/evaluate.test.cjs
node node/tests/evaluate.cjs
node node/tests/evaluate.cjs --csv node/evaluation/objective4-margin-1c/samples.csv --out node/evaluation/replay-margin-1c
python -m unittest discover -s backend/tests -v
node --test frontend/tests/live.test.cjs frontend/tests/workspace.test.cjs
```

Alternatively set `ZIG_EXE` to an installed Zig compiler. The runner compiles
the actual C++ header to WebAssembly on every run and executes it with Node's
built-in WebAssembly engine. The tiny test `cmath` adapter uses compiler finite
and NAN builtins; device compilation uses the Arduino C++ standard library.
This avoids maintaining a second algorithm in Python/JavaScript.

The deterministic synthetic suite (seed 417) contains 20 trials each of normal
fluctuation, brief spikes, threshold oscillation, sustained heat, noise with
invalid readings, and gradual overheating. Ground truth describes the underlying
hazard, not the noisy observation. Both algorithms see identical raw values.
Baseline is immediate raw threshold detection, retaining state on invalid data.
Proposed uses median/confirmation/hysteresis. Independent trials reset state.

Outputs: `evaluation/objective4-margin-1c/Report.md`, `results.json` (per-trial counts and
latencies), `samples.csv` (raw input, labelled truth and both decisions).

Primary false alarm rate = negative ground-truth windows containing at least
one false rising alarm edge / all negative ground-truth windows, multiplied by
100. A window is a contiguous hazard=0 interval within a trial. Also report
false activation count, false activations/all activations, true detected events,
missed events, each latency, and all rising/falling switches per hour. Continuing
an alarm during recovery is not a new false activation. An alarm already active
at true onset has zero event latency; its earlier false activation still counts.
Acceptance requires FAR <5%, no missed genuine events and max latency <=30 s.

Custom CSV requires `scenario,time_s,temperature_c,hazard`; optional `family`.
Use simple unquoted identifiers, increasing seconds within each scenario, a
blank/NaN for invalid readings, and explicit hazard 0/1 labels. Capture every
2-second read. Gaps are accepted and reset evidence when >4 s; each scenario
starts a fresh device. For real experiments use an independent reference and
prelabel event boundaries; the monitored DHT22 alone cannot establish truth.
Saved temperature_state rows preserve online raw and filtered diagnostic data;
export and label them before replay. Invalid samples are never encoded as zero.

Synthetic acceptance demonstrates only the chosen sequences. Add independent
physical recordings, longer spikes, drift, sensor placement effects, stuck-valid
readings and fault intervals before making deployment or population FAR claims.
With zero observed false windows, uncertainty is still nonzero; no confidence
bound or independent physical validation is claimed.

## Presentation demonstration

1. Run tests and replay; show Report.md and samples.csv, stating synthetic scope
   and the false alarm denominator before discussing targets.
2. Start `python backend/server.py`, then compile/upload the correct room build
   using node/README.md. The backend applies migration 009 on startup.
3. Open Remote Sites → the room. At normal temperature show measured/filtered
   values, normal state and AUTO fan. Keep the normal temperature at least the
   margin below the activation limit so recovery can be demonstrated.
4. Demonstrate a brief spike with replay; on the device use controlled gentle
   warming. Observe pending then confirmed alarm and fan ON. Measure from an
   independently observed threshold crossing, rather than from pending status.
5. Move temperature into the hysteresis band and show the alarm remains active;
   cool to the recovery threshold for ten filtered seconds and show clearance.
6. Disconnect dashboard/Wi-Fi after heating and verify fan locally. Reconnect
   and inspect queued alert delivery. Disconnect DHT22 data safely, verify fault
   indication and fan fail-safe, then restore and wait for fresh recovery proof.
7. Independently test smoke/buzzer with an appropriate safe sensor stimulus and
   confirm temperature processing does not suppress it. Record physical output,
   sampling times, reference temperature, alert onset and recovery separately.

Compilation, software tests and reported GPIO states do not establish physical
sensor accuracy, relay wiring, airflow, fire response, power cycling behaviour
under every storage failure, or achieved physical false alarm/latency targets.

## Recovery margin revision — 20 November 2026

The current recovery margin is 1 °C, reduced from 2 °C at the user's request.
The continuous 10-second filtered recovery timer and sensor-fault/overheating
fan interlocks are unchanged. At the current site thresholds, SITE001 recovers
at <=27.5 °C and SITE002 at <=26 °C. These site thresholds remain remotely
configurable. Recompile and upload the matching application to each ESP32 to
apply the margin; the existing MQTT threshold command does not carry it.

The original 2 °C results in evaluation/objective4/ and the 17 November
validation record are historical evidence and are retained. New replay output
is written to evaluation/objective4-margin-1c/. The runner accepts --margin
for explicit comparisons. The original interlock behavior described in this historical revision is superseded
by the explicit five-minute manual policy in ../MANUAL-OVERRIDES-SMOKE.md.

Validation of this revision: both NODE001 and NODE002 applications compiled
with ESP32 Arduino 3.3.11 (1,210,121 bytes program, 120,132 bytes globals).
Ten firmware/evaluation tests passed, including a direct comparison showing
that 26 °C clears a latched alarm at a 27 °C limit with a 1 °C margin,
while the old 2 °C margin keeps it active. The synthetic suite still records
0/160 false-alarm windows, 40/40 genuine events detected, and maximum 14 s
detection latency. These are software results only. Build logs, matching
application images and hashes are under evaluation/temperature-margin-1c/.

Neither board was flashed for this revision. Only COM4 was discovered; its
passive serial output did not identify a node, and esptool failed to enter
download mode (wrong boot mode 0x13). No flash write was attempted. Identify
the correct node and place its ESP32 into BOOT/download mode before uploading
its matching application. Preserve NVS, the partition layout and the LittleFS
queue; do not erase or reformat flash to apply this margin change.

### NODE002 deployment — 20 November 2026

Uploaded the verified 1 °C-margin NODE002 image on user-identified COM5
(MAC b0:cb:d8:c9:cd:14). A complete 4 MiB flash backup was read first;
its app0 image hash matched the previous documented NODE002 application.
OTA sequence 1 and its CRC selected app0. Only the application at 0x10000
was written, with esptool written-data hash verification; partition table,
NVS, OTA metadata and LittleFS were not written. The manual BOOT/RESET
sequence followed by --before no-reset was needed to connect.

Post-upload Serial confirmed NODE002, advancing temperature/humidity,
healthy sensor status, LittleFS available=1 and Wi-Fi/UTC/MQTT ready.
The dashboard received the new boot identifier and configuration revision 15
was applied without error. Its saved limit is now 28.5 °C, giving a recovery
threshold of 27.5 °C with the unchanged 10-second confirmation. The captured
normal reading was 27.6 °C with fan output OFF. This verifies upload and
reporting, not a newly induced overheating/recovery or physical airflow test.
Evidence is under evaluation/temperature-margin-1c/node002-com5/. NODE001
has not received this margin revision yet.

### NODE001 deployment — 20 November 2026

Uploaded the matching 1 °C-margin NODE001 image on user-identified COM5
(MAC 1c:c3:ab:c2:7d:d8). A complete 4 MiB backup, partition layout, OTA
sequence/CRC and the prior NODE001 application hash were verified first.
Only app0 at 0x10000 was written and its data hash verified by esptool.
NVS, OTA metadata, partition table and LittleFS were not written. The manual
BOOT/RESET sequence was needed. After backup at 460800 baud, the next
connection needed --chip esp32 --before no-reset-no-sync at the same speed;
the initial lower-speed synchronization attempt performed no flash write.

Serial confirmed NODE001, temperature without sensor fault, buzzer output OFF,
LittleFS available=1 and Wi-Fi/UTC/MQTT ready. Fresh dashboard data from a new
boot identifier confirmed configuration revision 16 applied without error.
The saved activation limit remained 28.5 °C, making recovery <=27.5 °C for
10 continuous filtered seconds. The last captured filtered value was 27.6 °C,
with the inherited alarm and fan ON, consistent with remaining above recovery.
No forced hazard, physical airflow or full recovery experiment was performed.
Evidence: evaluation/temperature-margin-1c/node001-com5/. Both nodes have now
received the margin revision; earlier pending-upload statements above describe
their respective earlier checkpoints.

Severity revision (22 November 2026): pending-temperature warnings use the existing threshold and timer; a confirmed alarm escalates to Critical. Warning persistence never restores the local active heat flag or switches the fan. See ../SEVERITY-REVISION.md.

Cooling-stage revision: see [../TEMPERATURE-RECOVERY.md](../TEMPERATURE-RECOVERY.md) for the current Warning transition, persistence, contract, tests and deployment evidence.


## Five-minute controls and manual smoke reset

Current policy: [MANUAL-OVERRIDES-SMOKE.md](../MANUAL-OVERRIDES-SMOKE.md). Manual fan/buzzer
ON/OFF lasts 300 seconds and leaves alerts unchanged. MQ-2 alarms remain latched
until explicit device-confirmed reset; the dashboard distinguishes Silence (5 min)
from Clear smoke alarm & stop buzzer. Migration 011 adds reset tracking; the
clear API returns `clear_pending: true` while waiting for device confirmation.
See the policy for topic fields, UTC timestamps, identifiers, errors and validation.
