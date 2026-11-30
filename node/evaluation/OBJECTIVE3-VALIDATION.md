# Objective 3 — validation record

Session: 20 November 2026, Africa/Blantyre. This record separates deterministic
software experiments from ESP32 transmission tests and real sensor performance.
Requirements and commands: `../OBJECTIVE3.md`.

## Verified software results

The downloaded starter package was preserved under `objective3/starter/` and its
40 original trials reproduced locally with C++ assertions enabled. The actual
JSON encoder was then independently decoded and analyzed, rather than relying
only on the C++ generator's in-memory floats.

The expanded fixed model used 100 positive and 100 flat trials, each representing
one hour of common 5-second samples, with deterministic uniform ±0.12 °C noise.
All three strategies saw exactly the same samples. The 200 seeds/trial labels and
every encoded message are retained in `objective3/extended-wire.log`; results are
in `objective3/extended-analysis.json` and `objective3/extended.csv`.

| Metric | Raw | 60 seconds | 300 seconds |
|---|---:|---:|---:|
| Messages per modeled hour | 720 | 60 | 12 |
| JSON payload B/min | 1,052.25 | 174.33 | 35.00 |
| MQTT PUBLISH B/min | 1,520.25 | 216.33 | 43.60 |
| Reduction in MQTT PUBLISH bytes | baseline | 85.77% | 97.13% |
| True positive / false negative | 100 / 0 | 100 / 0 | 100 / 0 |
| True negative / false positive | 100 / 0 | 100 / 0 | 100 / 0 |
| Sensitivity / specificity | 100% / 100% | 100% / 100% | 100% / 100% |
| Balanced classification accuracy | 100% | 100% | 100% |
| Maximum absolute slope error, °C/hour | 0.02933 | 0.02964 | 0.02849 |
| Synthetic early-decision availability | 905 s | 960 s | 1,200 s |

Both aggregation strategies pass the 1,000 B/min criterion at the **MQTT PUBLISH
layer** and the chosen synthetic classification criteria. Raw exceeds the budget
even at the JSON payload layer in this schema. The early-decision times follow
the explicit 15-minute minimum and two-consecutive-positive rule; they are logical
simulation results, not measured hardware detection latency. No flat control
produced a confirmed early positive. Results are model-specific, with paired noise
seeds, and are not field-reliability or physical-thermometer accuracy estimates.

Additional C++ checks passed for excluded nonfinite samples, independently known
min/max/means, partial and empty windows, millis rollover, buffer truncation and
MQTT Remaining Length boundary sizes. Six adversarial analyzer checks passed,
including a duplicate replacing a missing record without changing message count,
an incomplete window, nonfinite values, wrong-node identity, and a plausible but
incorrect aggregate mean. Every primary aggregate was independently recomputed
from its captured raw input samples within combined three-decimal rounding error.

One supplementary ramp and paired flat stress case added ±0.5 °C deterministic
noise, a +3 °C / 15-second transient, and a skipped nonfinite sample every 37
input slots (20/720 missing). Both cases retained their slope classification in
all modes: ramp estimates 2.0128–2.0134 °C/hour; flat 0.0130–0.0135 °C/hour. There
were 700 raw records, 60 one-minute records and 12 five-minute records per case.
Twenty one-minute windows and all twelve five-minute windows had partial sample
counts. These are deliberately **incomplete primary trials**, not additional
accuracy passes. Evidence: `objective3/robustness-wire.log` and
`objective3/robustness-analysis.json`.

## ESP32 status

The temporary bench compiled using ESP32 Arduino 3.3.11: 896,628 bytes reported
program storage (68%) and 46,936 bytes global RAM (14%). Build evidence is
`objective3/build.log`. The application image written by esptool is 896,784 bytes;
its transfer was hash-verified. Compilation and image transfer are distinct checks.

A fresh complete 4,194,304-byte pre-test backup was taken and its app0 prefix
matched the known restored production binary. The exact full app0 partition was
saved for restoration. Automatic download-mode entry failed; the user manually
operated BOOT/EN. A subsequent connection failure occurred before any data write;
the successful upload followed another manual entry. Failed connection logs are
retained under `objective3/device/connection-attempt1/`.

The authorized hardware experiment consists of a 600-real-second injected ramp
and a 600-real-second flat control. The NOC capture and serial counters are in
`objective3/device/`.

The ramp completed in exactly 600,000 device milliseconds with `valid=1` and zero
failed writes. Strict NOC analysis found every unique expected slot and full
sample count. Raw / agg60 / agg300 received counts were **120 / 10 / 2**.

| Ramp measurement | Raw | 60 seconds | 300 seconds |
|---|---:|---:|---:|
| NOC payload B/min | 1,041.5 | 172.3 | 34.3 |
| NOC reconstructed MQTT PUBLISH B/min | 1,509.5 | 214.3 | 42.9 |
| Device accepted socket-write B/min | 1,513.1 | 222.3 | 52.4 |
| Received slope, °C/hour | 2.000024 | 1.999636 | 2.004000 |

Socket totals include each connection's MQTT control traffic as defined in the
protocol. The NOC matched every successfully written PUBLISH payload; QoS 0
success alone was not treated as proof of receipt. Ten-minute and hour-long byte
rates differ slightly because elapsed timestamps have different digit lengths
and the short run amortizes connection overhead over fewer minutes. These
measurements cover only the experimental temperature/humidity streams.

The flat control also completed in exactly 600,000 device milliseconds with
`valid=1`, the same **120 / 10 / 2** received counts and byte totals, zero failed
writes, and **0.000000 °C/hour** slopes in every strategy. All 264 publications
across the pair match the device's successfully sent counts and payload totals.
Every aggregate matches its captured raw inputs within JSON rounding tolerance.
Evidence: `objective3/device/serial.log`, `wire.jsonl`, `analysis.json` and
`reconciled-results.json`.

### Restoration findings

The exact original 1,310,720-byte app0 partition was restored. The first complete
4 MiB readback matched app0, app1, the bootloader/partition table, LittleFS and
every other region except NVS. There were 241 differing bytes in NVS, including
the `cal_data` radio-calibration key. ESP-IDF's PHY layer persists calibration
separately from the requested RAM-only Wi-Fi settings. The original 20,480-byte
NVS partition was therefore restored from the verified pre-test backup, and that
write was hash-verified. Credentials/queue contents were never printed or shared.

The following verification read encountered a serial block-length error, so the
full comparison was retried read-only at 230400 baud. That read completed in
194.8 seconds and verified **all 4,194,304 bytes identical** to the pre-test backup,
before the production application restarted. SHA-256:
`0e32a6cc409530b4d3932a0bd816171585ab15ff4e2299e7ec65a194a7b26d21`.
Firmware and NVS restoration were not declared complete from write success alone.
Evidence includes
`pre-nvs-restoration-differences.json`, the retained private before-repair image,
`restore-nvs-and-verify.log`, `verify-full-slower.log` and
`full-flash-restoration.json`.

The Windows lab hotspot was then found **Off**; the original production firmware
was running with an available empty queue but could not join Wi-Fi. Starting the
existing hotspot with its saved configuration unchanged returned `Success / On`.
This was a connectivity-restoration step, not another firmware change.

The separate production functionality gate **passed**. Serial confirmed
`queue=0 available=1` and `Wi-Fi=UP UTC=READY broker=UP`. Three independent dashboard
snapshots over ten seconds showed advancing real NODE001 temperature, humidity
and smoke readings, each received within the 12-second verification bound. Zero
`NODE001_P3_BENCH` delivery rows were found in the production SQLite database.
The original production source files were not edited. Earlier Objective 2 outage
and mixed-priority physical tests were not repeated; exact firmware/data
restoration and current queue/connectivity/fresh-reading checks are the regression
evidence for this session.

Final evidence: `objective3/device/restoration.json`, `restored-serial.log`,
`hotspot-restoration.json`, `restored-snapshot.json` and
`production-function-verification.json`. The full-flash equality applies **before
normal execution resumes**; normal production logging can subsequently change
flash legitimately.

## Execution outcome

The requested synthetic and short ESP32 bandwidth-path tests are complete, and
NODE001 production monitoring has been restored and verified. The existing
“Test Objective 3 Aggregation” ChatGPT Web conversation was read and used to
confirm the proposal criteria and explicit classification/delay definitions;
verified software results were reported there, followed by a routine completion
notice. Automatic approval review rejected posting the detailed final device and
test-result payload because that specific sensitive transmission was not
authorized at that point. The user subsequently explicitly approved sending the
detailed Objective 3 results to the same existing Web conversation. A factual
summary of the synthetic model/results, short ESP32 trials, bandwidth accounting,
exact restoration and recorded final health, and remaining limits was then posted
and verified in the conversation. That approval applies to this transmission;
approval settings were not changed. No flash backups, credentials, private personal
data or production database were uploaded.

## Interpretation and open evidence

The software results favor 300-second windows for minimum traffic and 60-second
windows for earlier updates/decisions. Sixty-second aggregation is a reasonable
engineering candidate when that responsiveness matters; the original hypothesis
does not make it automatically superior. Both candidates preserve the modeled
slow linear ramp. Production integration and any selection should retain every
existing immediate safety path and Objective 2 durable-alert behavior.

The two short hardware trials cannot establish the 60-minute primary accuracy
result or the ≥15-minute early-decision rule. No controlled physical temperature
ramp or independent reference thermometer has been tested. Complete IP/Wi-Fi
traffic is unavailable because the packet-capture driver denied access. NOC JSONL
and the independent analyzer provide experiment storage; InfluxDB is not configured
and its dashboard query path has not been tested. The report therefore does not
claim every proposal-level Objective 3 acceptance criterion is physically complete.
