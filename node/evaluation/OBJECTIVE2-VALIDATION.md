# Objective 2 validation — 19 November 2026

> Later physical follow-up: see [OBJECTIVE2-PHYSICAL.md](OBJECTIVE2-PHYSICAL.md) for the controlled NODE001 Wi-Fi, EN reset, full VIN interruption, backend-outage and mixed-priority/timing results collected on 20 November CAT, the ingestion defect/fix, and verified restoration of production firmware. The original software-only implementation record below is preserved chronologically; its statements about upload and physical checks describe that earlier stage.

Implemented and validated in the FYP workspace. No ESP32 was uploaded, no physical power cut or hazard was generated, and the live database/broker configuration was not changed. Synthetic tests used temporary databases and isolated brokers.

| Check | Actual result |
|---|---|
| Production C++ persistent queue, assertion-enabled Windows host | 14 scenario groups passed |
| Production C++ MessageSender, deterministic FreeRTOS/MQTT host adapters | 4 scenario groups passed |
| Short checkpoint write interruption boundaries | 1790 byte cut points passed |
| Existing sensor/temperature/safety algorithm tests | 9 passed |
| Backend unit, HTTP and isolated MQTT regressions | 60 passed |
| Dashboard controller and existing workspace regressions | 31 passed |
| Python bytecode compilation / JavaScript syntax checks | Passed |
| Isolated broker restoration, priority delivery, lost receipt and SQLite deduplication | 4/4 unique messages, 3/3 critical/emergency, 100% unique delivery |
| Maximum critical restoration-to-application-receipt latency | 2.071642 s |
| Delivery persistence order / duplicate logical alerts / retries | [1,1,2,3] / 0 / 1 |
| Explicit LittleFS empty-image generation | Passed with installed mklittlefs 4.0.2; no device accessed |
| Existing alert detail browser layout | Inspected 1280x800 and 390x844, with 375 px usable mobile document width; no horizontal document overflow observed |

The assertion-enabled host queue executes the actual production NodeAlerts.cpp and AlertJournal.h. It covers priority/FIFO, preemption and late receipts, wrong/lost acknowledgments, restart recovery, active episode recovery without UTC, protected critical/emergency admission capacity, full queue, interrupted writes, rename/remove errors, CRC fallback, fail-closed mount/corruption handling, failed receipt-removal checkpoints, unchanged-sample flash avoidance, counters, all NVS v1/v2/v3 imports and failed legacy inspection. It replaces physical filesystem calls with an in-memory adapter; it does not emulate LittleFS internals. Both C++ harnesses explicitly undefine NDEBUG because Zig optimization otherwise disables C assertions.

The sender harness executes actual MessageSender.cpp with deterministic FreeRTOS/MQTT adapters. It proves no publish occurs in enqueue, urgent traffic is selected first, stale-connection frames are discarded, urgent replacement works and ordinary capacity is bounded. It does not establish task scheduling, network timing or stack headroom on the ESP32.

The end-to-end experiment consumes immutable envelopes emitted by the actual firmware host queue, restores a real isolated Mosquitto broker, runs the production Python subscriber and uses real FULL-synchronous SQLite commits. The first application receipt is deliberately discarded after persistence. Identical replay receives another receipt with exactly one logical alert. Measured receipt latency is an upper bound on NOC persistence latency; the reference is broker availability before client reconnection. This does not measure physical Wi-Fi restoration or guarantee 60 seconds for all backlogs/networks. The finite queue cannot guarantee lossless indefinite outages or events not committed before a flash failure.

Detailed metrics and immutable wire evidence: objective2/results.json, objective2/Report.md, objective2/firmware-host.log, objective2/sender-host.log. Regression logs: objective2-backend-verified.log, objective2-frontend.log, objective2-sensor-regression.log. Firmware logs: build-objective2.log (initial simulation-enabled compilation), build-objective2-final.log and build-objective2-final-quota.log (production NODE001). Compile output and source-snapshot verification are summarized in the final build entry below.

Browser validation used a temporary software-preview database labelled OBJECTIVE2 SOFTWARE PREVIEW and a loopback preview server. The existing alert list and detail dialog correctly showed SIMULATED source, emergency priority, unknown UTC/device uptime, separate NOC receipt time and unknown delay. The preview server/tab were stopped and the viewport reset.

Remaining physical checks: explicitly provision only a confirmed empty filesystem if needed; upload the matching room build; execute A-G from ../OBJECTIVE2.md; power-cycle during committed queue/ACK updates; measure all emergency persistence latencies from independently observed network restoration; record queue depth, generated IDs, losses, retries and priority; measure flash checkpoint jitter/wear and local DHT/MQ-2/PC817/fan/buzzer operation during outages. TLS timing and room-2 compilation/upload are separate follow-ups. Existing anonymous hotspot mode authenticates neither alerts nor receipts; deployment reliability assumes a trusted broker or the existing TLS/per-node ACL configuration.

## Final build

Final production NODE001 build, simulation disabled: **1,208,549 bytes flash (92% of 1,310,720)** and **119,892 bytes static RAM (36% of 327,680)**. Runtime sender queues/task stacks allocate additional heap; static RAM is not a measurement of runtime heap headroom. All eight changed firmware headers/source files matched the Arduino build snapshot after removing Arduino-generated #line directives; evidence is objective2/source-build-verification.txt. The default partition layout was retained. The initial simulation-enabled ESP32 build also compiled, and the final simulation branch executes in the assertion-enabled host harness; no separate final NODE002 ESP32 build is claimed.

The user will upload manually. No automatic upload or device filesystem initialization was performed.
