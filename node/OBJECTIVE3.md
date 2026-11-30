# Objective 3 — bandwidth and trend experiment

This work compares raw 5-second temperature/humidity readings with independent
60-second and 300-second min/max/mean windows. It is an isolated experiment;
the validated Objective 2 production firmware is not modified on disk.

## Requirements and experimental definitions

Verified against `C:/Users/perie/Desktop/Project_Proposal_Draft_8.pdf`, page 14
Table 1, page 17 section 8.3.3, and page 18 section 8.5. The project requires
comparison of all three strategies, a known +2 °C/hour ramp, bandwidth at or below
1 KB/min per node, and at least 95% trend detection accuracy. The copy under
`../project docs/08_CEMS_for_Tele_Equipment.pdf` contains the corresponding
requirements at different page numbers.

The proposal does not define accuracy mathematically, the byte-accounting layer,
or a numerical trend-decision deadline. The following are experimental choices,
confirmed in the existing “Test Objective 3 Aggregation” ChatGPT Web discussion:

- Use 1 KB = 1,000 bytes; evaluate each strategy individually.
- Primary software trial: one simulated hour, 720 common input samples, uniform
  deterministic noise within ±0.12 °C. Ramp is +2 °C/hour; flat control is 0.
- Estimate slope by ordinary least squares, using sample times for raw records
  and window midpoints for aggregate means. Rising means slope ≥1.5 °C/hour.
- Report sensitivity, specificity, balanced accuracy and confusion matrices;
  require both sensitivity and specificity ≥95% for the synthetic model.
- Seeds: `1234567 + trial * 97`, with the same sample sequence across all three
  strategies. Ramp and flat controls use paired noise seeds. The extension to
  100 ramps and 100 controls retains the original model and first 20 seeds;
  this is an expanded reproducibility check, not an untouched holdout.
- Synthetic early-decision comparison: wait at least 900 elapsed seconds and
  three observations, then require two consecutive positive decisions. Evaluate
  on each newly available raw record or completed aggregate. This compares
  logical decision availability, without physical network latency.

## Measurement boundaries

Payload bytes are the UTF-8 JSON body. MQTT PUBLISH bytes include the topic,
fixed header, variable Remaining Length and body at QoS 0. Device socket-write
bytes also include MQTT CONNECT, PINGREQ and DISCONNECT packets successfully
accepted by the TCP API. The latter exclude server-to-device MQTT bytes,
TCP/IP/Wi-Fi headers, TCP acknowledgements and link retransmissions.

The NOC independently captures messages on
`fyp/objective3/NODE001_P3_BENCH/raw|agg60|agg300`. Counts alone are insufficient:
the analyzer checks identities, unique aligned time slots, exact window bounds,
12/60 samples per full aggregate, finite values, min/mean/max ordering and slope.
It also independently recomputes each aggregate from its captured raw samples,
allowing only the documented combined JSON-rounding tolerance of 0.0011.
Neither experimental payloads nor alerts are sent to production topics.

### Experimental wire contract

| Fields | Meaning / units |
|---|---|
| `node`, `mode` | Fixed experiment identity `NODE001_P3_BENCH`; `raw`, `agg60` or `agg300`, matching the topic suffix |
| Raw `at_ms` | Scheduled elapsed milliseconds since this trial began; no UTC timestamp |
| Raw `temp`, `humidity` | Temperature in °C; relative humidity in %RH |
| Aggregate `start_ms`, `end_ms` | Inclusive start / exclusive end, elapsed milliseconds in this trial |
| Aggregate `n` | Number of finite temperature-and-humidity sample pairs included |
| `t_min`, `t_max`, `t_avg` | Temperature minimum, maximum, arithmetic mean in °C |
| `h_min`, `h_max`, `h_avg` | Relative humidity minimum, maximum, arithmetic mean in %RH |

Numbers are encoded to three decimal places. Nonfinite input pairs are excluded;
an empty window produces no record. A partial window retains its real sample
count and is rejected as incomplete by the primary analyzer. Serialization that
would overflow its bounded buffer returns zero. QoS 0 has no application receipt
or retry here; a socket failure invalidates the trial, and missing/duplicate NOC
time slots invalidate completeness. The NOC observer adds a capture-side trial
label and UTC Unix receive time in seconds. Ramp/flat labels and synthetic
provenance are experiment metadata; these payloads must never be passed off as
normal production sensor envelopes. The serial `P3,START` and `P3,END` lines
delimit the trial and expose actual wall duration and timing validity.

Windows `pktmon status` returned “Access is denied.” Complete interface-level
traffic has therefore not been captured. Socket/MQTT results must not be reported
as complete IP/Wi-Fi bandwidth. InfluxDB is not configured in the running backend;
this experiment uses NOC JSONL storage and an independent analyzer, and does not
claim the proposal's InfluxDB/dashboard-query path has been validated.
The measured stream contains temperature and humidity only. Production smoke
messages, heartbeats, time synchronization, alerts and storage receipts are not
included; a complete production-node bandwidth budget remains a separate check.

## Temporary ESP32 experiment

The user identified the only available board as production NODE001 and authorized
backup, temporary testing and restoration. A fresh 4 MiB flash backup is verified
against the documented restored production application. The exact app0 partition
is saved for restoration. Bootloader, partition table, NVS, app1 and LittleFS are
outside every application write. The Wi-Fi SDK nevertheless updated radio
calibration metadata in NVS during the experiment, so its original partition was
separately restored from the verified backup after readback detected the change.
Flash backups remain local and ignored by Git.

`test/Objective3Bench/Objective3Bench.ino` uses the existing private `Secrets.h`
without copying credentials. It uses the installed ESP32 WiFiClient implementation
and a small MQTT 3.1.1 QoS 0 encoder; no new Arduino library was installed. It opens
one connection per strategy so socket counters include each strategy's own
keepalive/connection overhead. Synthetic inputs bypass the DHT22. GPIO32 and
GPIO33 are held LOW; normal sensing, alarms and actuation are suspended during
the temporary experiment. It never initializes or writes the flash filesystem,
and `WiFi.persistent(false)` requests RAM-only Wi-Fi storage.
That API does not prevent SDK PHY calibration persistence. The first restoration
readback detected 241 changed NVS bytes including the `cal_data` key; firmware,
LittleFS and every other region already matched. Restoring the original 20 KiB
NVS partition was therefore required for the exact pre-restart comparison.

Commands `r` and `f` start respectively a 600-real-second ramp and flat control.
Expected counts per trial are 120 raw, 10 agg60 and 2 agg300. Actual time is not
accelerated. More than 250 ms of sampling lateness, a disconnected socket or
partial write invalidates a trial. The two short trials check the real ESP32/MQTT
path; they do not constitute 60-minute hardware accuracy trials or satisfy the
15-minute early-decision observation rule.

After testing, the runner restores the full original app0 partition and reads
back the whole flash before starting normal execution. Byte-for-byte equality
with the pre-test full backup is the data-preservation gate. Normal MQTT readings,
UTC readiness and an available empty Objective 2 queue are checked separately.
The CH340 board may require holding BOOT, tapping EN, then releasing BOOT before
each new flashing session. Compilation is not device evidence.

## Actual commands

From the repository root, using existing installed tools:

```powershell
$env:ZIG_GLOBAL_CACHE_DIR="$pwd/node/tests/.cache/global"
$env:ZIG_LOCAL_CACHE_DIR="$pwd/node/tests/.cache/local"
$zig = "$pwd/node/tests/.toolchain/ziglang/zig.exe"
& $zig c++ -std=c++11 -O1 -UNDEBUG -Wall -Wextra -Werror -pedantic node/evaluation/objective3/starter/objective3_host_test.cpp -o node/evaluation/objective3/starter/objective3_test.exe
& node/evaluation/objective3/starter/objective3_test.exe > node/evaluation/objective3/reproduced.csv
python node/tests/prepare_objective3_extended.py
& $zig c++ -std=c++11 -O1 -UNDEBUG -Wall -Wextra -Werror -pedantic node/tests/objective3_host_test.cpp -o node/evaluation/objective3/extended.exe
Push-Location node/evaluation/objective3
& ./extended.exe > extended.csv
Pop-Location
python node/tests/analyze_objective3_extended.py
& $zig c++ -std=c++11 -O1 -UNDEBUG -Wall -Wextra -Werror -pedantic node/tests/objective3_edges.cpp -o node/evaluation/objective3/edges.exe
& node/evaluation/objective3/edges.exe
python -m unittest discover -s node/tests -p test_objective3_analysis.py -v

$cli = "$env:LOCALAPPDATA/Programs/Arduino IDE/resources/app/lib/backend/resources/arduino-cli.exe"
& $cli compile --config-file node/arduino-objective4.yaml --fqbn esp32:esp32:esp32 --build-path node/build-objective3 node/test/Objective3Bench
python node/tests/run_objective3_device.py --port COM5 --backup-only
# Re-enter download mode if necessary. Backups must already be verified.
python -u node/tests/run_objective3_device.py --port COM5
python node/tests/analyze_objective3.py node/evaluation/objective3/device/wire.jsonl --seconds 600 --output node/evaluation/objective3/device/analysis.json
python node/tests/summarize_objective3_device.py
python node/tests/verify_objective3_restoration.py
```

`-UNDEBUG` is necessary with the installed optimized Zig compiler: otherwise C++
`assert` checks are disabled. The runner refuses to overwrite the original backup.
Preserve each run's evidence before preparing another backup. Do not rerun the
hardware commands on an unidentified board.

For a manual restore after a reconnect failure, the installed Espressif Python
environment supports esptool's public Python API. The helper keeps one serial
connection open while restoring app0 and reading/comparing the full flash, then
resets into production. Enter download mode immediately before it:

```powershell
& C:/Espressif/tools/python/v6.0.1/venv/Scripts/python.exe node/tests/restore_objective3_single_session.py --port COM5
# Only when a saved readback proves every region except NVS already matches:
& C:/Espressif/tools/python/v6.0.1/venv/Scripts/python.exe node/tests/restore_objective3_single_session.py --port COM5 --connect-baud 460800 --nvs-only
python node/tests/finish_objective3_restoration.py --port COM5
python node/tests/verify_objective3_restoration.py
```

Do not run this alongside another active flashing process. The hardware runner
was updated to use the same single-session restore helper for future runs.
An already running flasher stub retained its 460800-baud setting; reconnecting at
that rate successfully avoided another manual boot sequence during the NVS repair.

Results and remaining limits are recorded in `evaluation/OBJECTIVE3-VALIDATION.md`.
