# Objective 3 — edge aggregation experiment (not production firmware)

**Status:** portable data-window algorithm and synthetic host tests; no ESP32, live MQTT broker, dashboard or real DHT22 measurement has been performed by this package.

## Specification (Project_Proposal_Draft_8, §8.3.3 and §8.5)
- Same 5-second sensor samples, 3 independent test streams: raw, 60-second min/max/avg, 300-second min/max/avg.
- Test a gradual +2 °C/hour temperature rise.
- Acceptance: <= 1 KB/min **per production strategy, per node** and >=95% trend detection accuracy.
- Do not sum traffic from the 3 streams to claim a production strategy's bandwidth.
- Instrument bytes **from the node** and observed network bytes; MQTT frame-size estimates exclude Wi-Fi/TCP/IP headers, keepalive and retransmission.
- Critical alerts are never aggregated or delayed, and Objective 2's LittleFS queue, receipt ACKs and SQLite deduplication remain intact.

## Portable C++ module
`Objective3Aggregator.h` is reusable without an ESP32. `onSample(elapsed_ms,tempC,RH,callback,ctx)` emits one raw record and updates 60/300-second windows. `advance(3600000,...)` closes the final 1-hour windows. A missing/invalid DHT reading is skipped and not fabricated. `encodeJson` defines the exact experimental payload schema.

## Synthetic unit tests (not physical experimental results)

```bash
g++ -std=c++11 -O2 -Wall -Wextra -Werror -pedantic objective3_host_test.cpp -o objective3_test
./objective3_test > objective3_synthetic.csv
```

This verifies message counts (720/60/12), 60-second and 300-second sample counts (12/60), JSON serialization, approximated MQTT frames, and linear regression over 20 ramp and 20 flat synthetic trials. Actual trend accuracy and link consumption are not proved until ESP32 and NOC tests.

## Next integration stage

1. Create a separate `objective3` testing branch and/or use the *second* ESP32. Save the validated NODE001 production firmware and its LittleFS data image; do not erase or overwrite Objective 2 merely to run a test.
2. Feed the aggregator with the **existing** validated DHT22 temperature/humidity reading stream (GPIO26 on NODE001). Make a 5-second sampling *tap* on existing sensor data rather than running a second DHT22 poller that changes the production 2-second sampling/median logic.
3. Publish Objective 3 measurements to an isolated namespace, e.g. `fyp/objective3/NODE001_P3_BENCH/raw|agg60|agg300`; do not let normal production subscriber parse experimental messages.
4. Put all 3 outputs on the NOC only **during the experiment**. Compare three individually and verify actual MQTT ingress by topic; compare device bytes and transport trace separately.
5. For a known reference trend, start with software-injected 2.00 °C/hour ramps labelled `synthetic` and flat controls; follow with an independent reference-thermometer physical test. Run enough independent trials to support >=95% trend-detection claim (at least 20 positive plus controls, ideally more). Use the same slope/detection decision and observation window for each strategy.
6. Evaluate at least these metrics: payload B/min, MQTT frame B/min (not same as on-wire bytes), captured IP B/min, message count, missing windows, slope error against reference, true-positive/false-positive counts, and trend detection delay.
7. Choose 60 or 300 s only after measuring the actual trade-off. Ensure all urgent safety messages bypass this telemetry aggregation.

## Important pitfalls
- The proposal says '95% trend detection accuracy' but does not mathematically define it. Pre-register a definition: true/false classification accuracy across positive/flat trials, plus slope estimation error, and report both rather than quietly redefining success.
- A single accelerated simulation of 2 °C/hour is not a real hour-long trend unless time is interpreted consistently. Do not relabel synthetic data as physical sensor performance.
- A single final window with a few samples does not count as a complete 60/300-second measurement.
- Including all three experimental streams at once will generate more traffic than any one selected production strategy.
- One-minute averages preserve slow linear ramps but may suppress short spikes. Safety alerts must be generated from every sensor update, not from the aggregate means.

## ESP32 bench sketch and NOC log

`Objective3Bench/Objective3Bench.ino` uses the reusable header. It is an **independent experiment**, not a replacement for production NODE001. Modify Wi-Fi/MQTT settings, install Adafruit DHT and PubSubClient libraries, then compile/upload to a spare ESP32 with a DHT22 on GPIO26. Synthetic mode bypasses physical temperature; it still transmits real MQTT traffic over the Wi-Fi link. The sketch has not been hardware-compiled or flashed here (ESP32 toolchain and hardware unavailable).

At the NOC, start capture **before** the 60-minute run:

```bash
mosquitto_sub -h YOUR_BROKER_IP -t 'fyp/objective3/NODE001_P3_BENCH/#' -F '%t %p' > p3_ramp.log
```

With `SYNTHETIC_INPUT=true, SYNTHETIC_RAMP=true`, allow the sketch to complete one hour. Then stop capture and analyze:

```bash
python3 analyze_capture.py p3_ramp.log --reference-slope 2
```

Repeat with `SYNTHETIC_RAMP=false` for a flat control, save `p3_flat.log`, and analyze with `--reference-slope 0`. Keep copies of serial logs and NOC capture. `analyze_capture.py` is provided as a tool; it is not a measured live result. Use Wireshark on the access point for physical on-wire bandwidth measurement if you want to include TCP/IP overhead.

The sketch does **not** write these experimental messages to the Objective 2 LittleFS queue, and it does **not** change production firmware. Any dropped messages or timing invalidations make that trial unsuitable for conclusive performance claims.
