# Objective 2 — core physical validation

Session: 20 November 2026, Africa/Blantyre (CAT, UTC+02:00). NODE001, ESP32 Dev Module, internal LittleFS. The scope is the principal requirements of an undergraduate final-year project: persistent storage, priority-based store-and-forward delivery, recovery and backend storage acknowledgement. This is controlled laboratory evidence, not an exhaustive reliability qualification.

## Observed results

| Core check | Physical evidence | Result |
|---|---|---|
| Normal operation and LittleFS | Prior deployment verified `available=1`, empty queue, UTC synchronization and real dashboard telemetry on VIN without USB. | Passed in the observed setup |
| Wi-Fi outage | PC817 power-loss and recovery generated while hotspot was off; both original records stored after reconnection, one device-resolved episode. Maximum hotspot-activation-command-to-storage interval under 8.4 s. | Passed functional delivery |
| EN reset while offline | Offline events retained original detection times across user-operated EN reset. Heartbeat boot identity changed. Both stored within 10.04 s of hotspot activation command. | Passed functional reboot recovery |
| Backend-only outage | Wi-Fi and broker remained on; production dashboard used `--no-mqtt`. Observer recorded 277 sends of the same pending open ID, zero corresponding receipts before restoration, and no stored row before restart. Both original records subsequently stored once and receipted, maximum 2.667 s from backend restart command. | Passed retention, receipt and deduplication checks |
| Complete VIN interruption | User disconnected the whole board's low-voltage supply and confirmed its power light off. Broker traffic stopped; after reconnection the original pending ID and parsed payload reappeared unchanged before ingestion resumed. Boot identity changed. Both pre-cut event records persisted once and received receipts after ingestion restoration, within 1.995 s of its restart command. | Passed controlled supply-cut recovery |
| Mixed-priority delivery and recovery timing | Four serial-generated synthetic records queued on the real ESP32 while the isolated broker was unavailable. Actual publication and SQLite persistence priorities were both **1, 1, 2, 3**. Fire preceded power loss within priority 1. Both emergency records were stored within a conservative **6.570 s** of broker restoration. All four IDs receipted exactly once logically; queue returned to zero. | Passed the defined final demonstration |

The earlier ambiguous VIN attempt is retained as inconclusive in `objective2/physical-restart-attempt-result.json`. It is not used as evidence for the later, clearly identified supply-cut pass.

## Final combined demonstration

Production NODE001 initially had `queue=0 available=1`. A complete 4 MiB flash backup was saved; the production restore image matched its backed-up application. The simulation-enabled demo was compiled with `CEMS_NODE_NUMBER=1 CEMS_OBJECTIVE2_SIMULATION=1`, uploaded to the application partition only, and hash-verified. No filesystem, NVS, partition-table or bootloader overwrite was required.

The demonstration used a separate SQLite database and temporary broker instance. Production ingestion was paused. The isolated database copied existing inventory/history for compatibility; new measurements were selected by the four unique `SIM-` IDs. No Influx flush worker ran for the demo, and zero of these synthetic IDs were found in the production database afterwards. The preview screenshot explicitly shows SIMULATED labels.

Serial commands `4,3,1,2` generated routine telemetry, high temperature, fire/smoke and power-loss envelopes respectively. They exercised delivery logic without changing real sensor state or fan/buzzer outputs.

| Criterion | Observed |
|---|---|
| Empty initial queue | 0, LittleFS available |
| Offline queue | 4 new pending records; stored counter increased from 1 to 5 |
| Publication priorities | 1,1,2,3 |
| SQLite persistence priorities | 1,1,2,3 |
| Equal-priority FIFO | Fire/smoke, then power loss |
| Unique synthetic receipts / generated | 4 / 4 |
| Database rows per synthetic message ID | 1 each |
| Conservative emergency persistence intervals | 6.266217 s and 6.569652 s |
| Final queue / rejected | 0 / 0 |

An independent TCP probe checked the broker on the laptop hotspot address. It recorded a failed probe before restoration and successful readiness after restart. The conservative reference, **23:10:05.578803 UTC on 19 November (01:10:05.578803 CAT on 20 November)**, precedes broker availability. The later failed/successful probe bracket was 23:10:05.691989–23:10:05.848332 UTC. SQLite receipt timestamps were obtained from committed records; application receipts were independently captured on MQTT. Therefore the reported intervals are conservative upper bounds for this broker-restoration experiment, including reconnect and subscriber readiness. Wi-Fi stayed available: this is not an independently measured hotspot-radio restoration experiment.

## Backend defect found and corrected

The first outage exposed identical telemetry samples replayed under new envelope IDs. A sensor/method/event-time uniqueness collision repeatedly disconnected ingestion. The backend now compares the complete original wire identity after substituting only the original message ID (excluding `replayed` as already documented). Identical samples commit their new delivery identity and receive a receipt without duplicating the point or outbox; changed content is rejected without disconnecting ingestion. All **64 backend regression tests passed**, including replay after outbox flush/restart and rejection of conflicting samples. A real queued alias recovered after deployment and fresh readings resumed. See `../../backend/API.md` for the updated contract.

## Restoration and evidence

The original production image, simulation disabled, was restored and hash-verified. Normal broker and full backend ingestion were restarted. Serial confirmed **`queue=0 available=1`** and **`Wi-Fi=UP UTC=READY broker=UP`**. The live dashboard received real temperature, humidity and smoke readings. The isolated preview and experiment observers were stopped.

The user then removed USB and restored VIN-only power. Three checks over ten seconds showed advancing NODE001 receipts, aged 0.525, 0.652 and 0.783 seconds, with fresh readings (26.1 °C, 67.7 %RH, smoke 0 at the final check). This verifies restored connectivity in that observed setup, not long-term electrical stability. Evidence: `objective2/priority-demo/final-vin-verification.json`.

Principal evidence under `objective2/`:

- `physical-test-result.json`: first Wi-Fi outage.
- `physical-en-result.json`: EN reset.
- `physical-backend-result.json`, `backend-outage-wire.jsonl`: backend outage and receipts.
- `physical-vin-result.json`, `vin-powercut-wire.jsonl`: full supply-cut recovery.
- `priority-demo/result.json`, `serial.log`, `wire.jsonl`, `restoration-probes.json`: final mixed-priority experiment.
- `priority-demo/dashboard-evidence.png`: isolated simulated-alert preview.
- `priority-demo/backup-verification.json`, `upload-demo.log`, `restore-production.log`: backup and image verification.
- `priority-demo/production-restored-serial.log`, `production-restoration-verification.json`: restored production state and absence of synthetic test IDs from the live database.
- `physical-recovery-backend-tests.log`: 64 passing backend regressions.

## Conclusion and limits

The principal Objective 2 requirements were demonstrated on NODE001 under the specified controlled laboratory conditions: persistent offline alerts, recovery across reset and complete supply interruption, priority/FIFO transmission, post-commit receipts, and duplicate prevention. The final defined four-message experiment met the 60-second target for both priority-1 records using a conservative broker-restoration timing reference.

Finite storage, flash endurance, saturation behaviour, interrupted checkpoint writes, and performance beyond these tested backlogs/networks were not physically qualified. Physical smoke/temperature calibration and actuator validation are separate from synthetic delivery tests. Per the user's undergraduate-project scope, these are limitations/future work rather than further tests required in this session. Host tests remain software evidence and are not reclassified as hardware measurements.
