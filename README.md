# Environmental Monitoring System for Remote Telecom Sites

Final-year project prototype with two ESP32 monitoring nodes and a central browser dashboard. Each node monitors temperature, humidity, smoke indication and a PC817 monitored-power input, with local fan and buzzer control.

## Repository layout

- `node/`: ESP32 Arduino firmware, host tests and experiment evidence.
- `backend/`: Python HTTP API, MQTT ingestion, SQLite migrations and optional InfluxDB integration.
- `frontend/`: HTML/CSS/JavaScript dashboard and controller tests.
- `project docs/`: project references and enclosure design.

## Run the dashboard

Use Python 3.11 or newer. From the repository root:

```powershell
python -m pip install -r backend/requirements.txt
python backend/server.py --seed
```

Open <http://127.0.0.1:8765/>. Run the MQTT broker separately using [backend/BROKER.md](backend/BROKER.md). The server starts MQTT ingestion; avoid starting a second subscriber with the same client ID. Local configuration belongs in `backend/.env`, which is excluded from Git.

SQLite provides relational data, latest observations, event history and a durable telemetry outbox. Historical telemetry integration with InfluxDB exists, but the documented Objective 3 experiments did not validate a running InfluxDB/dashboard-query path.

## Firmware

The current firmware targets ESP32 Arduino 3.3.11. Copy `node/EnvironmentalMonitor/Secrets.example.h` to the ignored `Secrets.h` and supply local configuration. Compile separately with `CEMS_NODE_NUMBER=1` or `2` for `NODE001/SITE001` and `NODE002/SITE002`. Follow [node/README.md](node/README.md) for libraries, pin assignments and build instructions. Preserve existing NVS and LittleFS data when updating a deployed device.

The temporary laboratory hotspot configuration uses anonymous plaintext MQTT. It is a local demonstration configuration; internet deployment requires an appropriately secured configuration.

## Current behavior and evidence

- [LittleFS store-and-forward](node/OBJECTIVE2.md) uses a bounded priority/FIFO queue, immutable retry identities and post-commit backend receipts. [Controlled NODE001 physical validation](node/evaluation/OBJECTIVE2-PHYSICAL.md) records the tested outage/restart scope.
- [Bandwidth comparison](node/OBJECTIVE3.md) is an isolated experiment comparing raw, 60-second and 300-second reporting. [Validation](node/evaluation/OBJECTIVE3-VALIDATION.md) separates synthetic results from short injected-input ESP32 trials; it is not production aggregation integration.
- [Temperature filtering](node/OBJECTIVE4.md) uses one DHT22, median filtering, continuous confirmation and hysteresis. Synthetic replay results do not establish physical sensor accuracy or field false-alarm rates.
- [Severity revision](SEVERITY-REVISION.md) defines Warning/Critical and the later humidity display-only dashboard policy.
- [Temperature recovery](TEMPERATURE-RECOVERY.md) documents cooling Warning while the heat latch remains active.
- [Manual controls and smoke reset](MANUAL-OVERRIDES-SMOKE.md) documents five-minute ON/OFF overrides, persistent smoke alarms and device-validated manual reset. These policies supersede earlier descriptions in historical records.

Two nodes have been observed reporting through a shared laptop hotspot and broker. Separate field links, independent 30-minute battery endurance and comprehensive physical sensor/actuator acceptance remain outside the collected evidence. Dated test counts describe their recorded revisions; they are not a claim that tests were rerun for this repository import.

## Checks

```powershell
python -m unittest discover -s backend/tests -q
node --test frontend/tests/*.test.cjs
node --test node/tests/temperature.test.cjs
node --test node/tests/evaluate.test.cjs
```

Consult the component guides for additional host harnesses and experiment procedures. Hardware experiments and flashing commands require the correct identified device and configuration.

Credentials, runtime databases, flash backups, downloaded toolchains and generated build outputs are excluded from this repository. Configure a fresh checkout from the supplied examples.
