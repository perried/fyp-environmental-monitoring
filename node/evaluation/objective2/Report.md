# Objective 2 observed software experiment — 19 November 2026

Software experiment: production C++ queue with in-memory LittleFS fault stubs; real isolated Mosquitto and SQLite; no ESP32 hardware.

| Measurement | Observed |
|---|---|
| Generated / locally committed / unique receipts | 4 / 4 / 4 |
| Delivery success (unique receipts / generated × 100) | 100% |
| Critical/emergency delivery | 3/3 |
| Maximum critical broker-restoration-to-receipt latency | 2.072 s |
| Persistence order | [1, 1, 2, 3] |
| Lost application receipts / retries | 1 / 1 |
| Duplicate logical dashboard alerts | 0 |
| Production C++ queue / sender host scenario groups | 14 / 4 passed |
| Queue capacity / emergency reserve | 32 / 16 slots |
| Interrupted-write byte cut points | 1790 |

Receipt latency is a conservative upper bound on confirmed NOC persistence: the receipt follows the SQLite FULL-synchronous commit. Start time is the isolated broker becoming reachable, before client reconnection/subscriptions. This is not ESP32 Wi-Fi recovery timing.

The actual C++ queue executes priority/FIFO delivery, unknown-clock capture, reserve/full behavior, committed recovery, every byte boundary of a short checkpoint write, rename/remove failures, CRC recovery, mount failure, and failed acknowledgment checkpoints. The host adapter models filesystem calls in memory. It does not prove LittleFS flash atomicity, wear, physical power-cut behavior, RF recovery, or local sampling/actuator timing. Firmware-host.log contains the immutable envelopes consumed by the real MQTT/SQLite experiment.

No live database, operational broker or device is used. Run the physical A–G procedure in ../../OBJECTIVE2.md before claiming hardware acceptance.
