# Objective 4 validation — 17 November 2026

Software validation completed in the FYP workspace. No firmware was uploaded,
no production database was changed by tests, and no physical device operation
was observed.

| Check | Actual result |
|---|---|
| ESP32 Arduino 3.3.11, esp32:esp32:esp32, NODE001 | Compiled: 1,115,669 bytes flash (85%); 78,740 bytes static RAM (24%) |
| Shared firmware C++ algorithm and evaluation tests | 9 passed |
| Backend unit, HTTP and isolated MQTT transport tests | 52 passed |
| Connected dashboard and existing fixture tests | 30 passed |
| Python backend bytecode compilation | Passed |
| Synthetic replay, 120 sequences, seed 417 | 0/160 negative windows with false activation; all 40 genuine events detected; 14 s maximum latency |
| CSV replay of saved synthetic inputs | Identical aggregate baseline/proposed results |
| Negative-control evaluation with sensor outage over genuine event | Correctly counted as missed and rejected by acceptance check |
| Browser layout | Inspected at 1280×800 and 390×844; panel wraps without horizontal document overflow |

Firmware compilation log: build-node1.log. Algorithm test log:
algorithm-tests.log. Backend/frontend logs: ../../backend/data/objective4-*-tests.log.
Measured comparison and labelled input/output: objective4/Report.md,
objective4/results.json and objective4/samples.csv. Mobile software-preview
screenshot: objective4-mobile.png. The screenshot uses an isolated temporary
database labelled SOFTWARE PREVIEW; the preview server was stopped afterwards.

Actual commands are in ../OBJECTIVE4.md. The installed arduino-cli executable
was outside PATH; compilation used its full path under the Arduino IDE backend
resources plus ../arduino-objective4.yaml to select the already installed board
packages. The sandbox prevented ESP compiler DLL loading and Zig temporary-file
renaming, and blocked test loopback sockets. Those checks succeeded when rerun
outside the sandbox. The final compile selected CEMS_NODE_NUMBER=1; NODE002 was
not separately compiled in this validation.

The tests execute the actual C++ temperature state machine and shared output
interlock in Node's WebAssembly engine. They cover median replacement/startup,
continuous confirmation, boundary equality, hysteresis/recovery, NAN/infinity/
range failures, interruptions, delayed samples, threshold changes, millis wrap,
manual-OFF safety priority and independent smoke buzzer forcing. They do not
execute the physical DHT bus, Wi-Fi radio, GPIO drivers or NVS hardware.

The backend and dashboard tests cover additive diagnostic storage, idempotence,
restart, old-message ordering, transactional rejection, legacy heartbeats,
pending/alarm/fault and stale rendering, and existing alert/actuator behaviour.
InfluxDB tests use existing mocked integration; diagnostic history uses SQLite.

Remaining: compile/upload the correct room identity; measure physical DHT22
sampling and accuracy, independent ground truth and hazard onset, detection
latency, real false alarms, relay polarity/airflow, recovery, unplugged and
stuck-valid sensors, power-cycle/NVS behaviour and continued local output while
the actual radio/dashboard is disconnected. Run the independent MQ-2/buzzer
hardware demonstration separately. Software-only acceptance is not physical
achievement of the <5% FAR / <=30 s targets.
