# ESP32 MQTT publishing

## Local clock fallback (19 November 2026)

After cold start on VIN, temporary plain-MQTT mode can synchronize UTC from the
running laptop backend over `cems/<node_id>/time/request` and `time/response`.
Internet NTP remains enabled. Requests retry every five seconds until a valid,
matching reply arrives within 1500 ms. Serial output reports
`Clock: synchronized using local MQTT server` followed by `UTC=READY`.
The laptop clock must be correct. See `../backend/API.md` for the full contract
and the trust limitations of anonymous hotspot mode. The dashboard server must
be restarted after updating `mqtt_ingest.py`; the broker needs no configuration
change. TLS mode still requires internet NTP before connecting.

Build for room 1 from the project root:

```powershell
& "$env:LOCALAPPDATA/Programs/Arduino IDE/resources/app/lib/backend/resources/arduino-cli.exe" compile --config-file node/arduino-objective4.yaml --fqbn esp32:esp32:esp32 --build-path node/build-clock-sync --build-property "build.extra_flags=-DCEMS_NODE_NUMBER=1" node/EnvironmentalMonitor
& "$env:LOCALAPPDATA/Programs/Arduino IDE/resources/app/lib/backend/resources/arduino-cli.exe" upload --config-file node/arduino-objective4.yaml --fqbn esp32:esp32:esp32 --port COM5 --input-dir node/build-clock-sync node/EnvironmentalMonitor
```

Use the actual COM port and node number. If automatic boot entry fails, hold
BOOT, tap EN, then release BOOT before retrying the upload with reset disabled.
Upload the application only; retain the provisioned LittleFS and stored settings.

On this laptop automatic boot entry failed. After manual BOOT/EN entry, the
application-only upload used (installed esptool 5.3.1):

```powershell
& "$env:LOCALAPPDATA/Arduino15/packages/esp32/tools/esptool_py/5.3.1/esptool.exe" --chip esp32 --port COM5 --before no-reset --baud 460800 write-flash 0x10000 node/build-clock-sync/EnvironmentalMonitor.ino.bin
```

Verified 19 November 2026: all 63 backend tests passed; the NODE001 firmware
compiled (1,209,693 bytes); application upload hash verification passed. A
physical EN restart recovered LittleFS and synchronized from the local MQTT
server with a measured 215 ms request/reply round trip. Serial reported
`Wi-Fi=UP UTC=READY broker=UP`, and the real dashboard API received fresh DHT22
temperature/humidity and smoke readings. Evidence is under
`evaluation/objective2/clock-sync-restart-serial.log`; this test used USB power.
The user then confirmed USB was removed and VIN-only power selected. Five
dashboard checks over 20 seconds showed advancing NODE001 receipts, each
0.55–1.91 seconds old, and fresh temperature, humidity and smoke readings.
Recorded evidence: `evaluation/objective2/clock-sync-vin-check.json`. This
confirms observed connectivity/telemetry in that setup, not long-term power
stability, sensor calibration or electrical acceptance testing.

### NODE002 deployment

Room 2 must be compiled with `CEMS_NODE_NUMBER=2`; the default build identifies
as NODE001 and would conflict with room 1's MQTT client ID. The deployed build:

```powershell
& "$env:LOCALAPPDATA/Programs/Arduino IDE/resources/app/lib/backend/resources/arduino-cli.exe" compile --config-file node/arduino-objective4.yaml --fqbn esp32:esp32:esp32 --build-path node/build-clock-sync-node2 --build-property "build.extra_flags=-DCEMS_NODE_NUMBER=2" node/EnvironmentalMonitor
```

Verified 19 November 2026 on the second ESP32 (MAC b0:cb:d8:c9:cd:14): full
4 MiB flash backup saved as `evaluation/objective2/node002-full-flash-before-clock-sync.bin`
with a SHA256 sidecar. Its actual partition table matched the default layout;
the entire 0x290000/0x160000 filesystem partition was erased/blank. After manual
BOOT/EN entry, esptool 5.3.1 wrote the room-2 application at 0x10000 and the
prepared empty LittleFS image at 0x290000; both hashes verified. NVS and the
bootloader were not written. NODE002 recovered LittleFS successfully and reported
`available=1`. A normal restart synchronized from the local MQTT server with a
222 ms request/reply round trip and reported `Wi-Fi=UP UTC=READY broker=UP`.
Dashboard receipts advanced and fresh `N2_TEMP01`, `N2_HUM01` and `N2_SMK01`
readings were verified. Evidence: `evaluation/objective2/node002-clock-sync-restart.log`
and `node002-clock-sync-dashboard.json` in that directory. This room-2 test used
USB power; VIN-only operation was not tested on the second board.

Objective 2 update (19 November 2026): [OBJECTIVE2.md](OBJECTIVE2.md) is the current
LittleFS priority/receipt, provisioning, test and hardware-demonstration guide.
Internal flash permanently replaces microSD.

Objective 4 update: the raw sensor publication interval remains 5000 ms.
An additive heartbeat diagnostic reports measured/median temperature, state,
severity and commanded fan output at approximately 2000 ms. Temperature alarms
now use median-5, 10-second confirmation and a configurable 1 °C recovery margin
with 10-second recovery confirmation. This supersedes older temperature timing
descriptions below. See OBJECTIVE4.md and ../backend/API.md (migration 009).
A latched temperature alarm now reports RECOVERING/WARNING while cooling at or
below the limit, with active=true and cooling retained until full hysteresis
recovery. See ../TEMPERATURE-RECOVERY.md for the current transition and contract.

The main sketch publishes every 5000 ms after Wi-Fi, UTC synchronization and
MQTT connection succeed. Local sensing and temperature-based fan control
continue during network failures. Threshold configuration and bounded fan/buzzer overrides are bidirectional. See `../backend/ACTUATORS.md` for the command/report contract.

## Configuration

### Current temporary hotspot mode

`Config.h` currently sets `mqttUseTls = false` and
`mqttUseAuthentication = false`. Local `Secrets.h` uses Wi-Fi `LINK` and
broker `192.168.137.1:1883`. MQTT uses plain TCP without a username/password
or certificate check. The credentials and CA retained in `Secrets.h` are unused
in this mode. This explicitly selected mode is not an automatic TLS fallback.

Run the separate hotspot broker and backend subscriber described in
[broker setup](../backend/BROKER.md#current-temporary-hotspot-mode).
The laptop hotspot must be enabled, and the inbound port 1883 firewall rule
requires Administrator PowerShell. Anyone connected to the hotspot can access
this temporary anonymous broker. UTC synchronization is still required for
event timestamps, even without TLS. Topic, payloads and retry behavior are unchanged.

Serial Monitor reports `MQTT: connected using plain TCP, anonymous access.`
Recompile and upload the firmware to apply these settings. To restore TLS,
enable both configuration flags and use port 8883 with an address covered by
the broker certificate; restore the backend TLS settings as well.

### Original TLS configuration (when re-enabled)

`EnvironmentalMonitor/Secrets.h` holds the local Wi-Fi settings, broker address,
port 8883, node username/password and public CA certificate. This file is ignored
by Git. Copy `Secrets.example.h` for another checkout. Never use the backend
account or copy the CA/server private keys onto the ESP32. The configured laptop
address is 192.168.10.88; changing it also requires a matching server certificate.

`Config.h` sets the node and sensor IDs, publish interval and NTP servers.
`pool.ntp.org` and `time.google.com` must be reachable for initial UTC sync.
TLS verifies the broker certificate; there is no insecure fallback. UTC is
required both for certificate validation and for backend event timestamps.
The ESP-MQTT and SNTP APIs are bundled in ESP32 Arduino 3.3.11, the version used
for compilation. No additional MQTT or JSON Arduino library is required.

## Message contract

Topic: `cems/<node_id>/messages`, QoS 0, retain false; application receipts provide durable alert confirmation. NODE001 belongs to
SITE001 (room 1); NODE002 belongs to SITE002 (room 2). Select the board identity
with CEMS_NODE_NUMBER in Config.h. Both rooms use the same pins and independent
local validation; no sensor agreement between rooms is required.

| Room 1 / room 2 sensor_id | sensor_type | value |
|---|---|---|
| N1_TEMP01 / N2_TEMP01 | temperature | DHT22 temperature in degrees C |
| N1_HUM01 / N2_HUM01 | humidity | DHT22 relative humidity, 0-100 %RH |
| N1_SMK01 / N2_SMK01 | smoke | MQ-2 temporally confirmed detection: 0 clear, 1 detected |

Retired TEMP02, HUM02 and SMK02 metadata/history is retained, disabled by backend
migration 005 for NODE001/NODE002. New telemetry from disabled sensors is rejected.

Each sensor is a separate JSON message with `message_type: telemetry`,
the selected `node_id`, `priority: 3`, `aggregation_method: raw`, `sensor_id`,
`sensor_type`, numeric `value`, `event_time` and `message_id`. Gas values use
the existing 3-second confirmation/hysteresis logic; they are not ADC counts,
Rs/Ro or ppm. Telemetry remains separate; NodeAlerts now emits alert/resolution envelopes as described below.
Fan events and MQ electrical diagnostics are not published.
Power is event-only. GPIO27 is sampled every 50 ms with 250 ms confirmation
on both edges and startup. A confirmed outage queues an CRITICAL `POWER_LOSS`
alert (priority 1); restoration queues `message_type: resolution` referencing
that episode's `alert_id`. No periodic power telemetry is sent. The power
alert is node-level and needs no sensor ID, value, unit or aggregation method.
Unknown startup state emits nothing; booting during an outage opens an episode
including before UTC is available, and booting with power present resolves a persisted
outage. Initially healthy power with no previous episode stays unknown remotely
until an outage/restoration is observed; heartbeat alone does not prove power.
An open/broken PC817 input is indistinguishable from absent mains. Before UTC
sync, transitions persist with unknown-clock metadata and device uptime; the
dashboard does not claim an exact detection time.
Confirmed events use the durable journal/receipt behavior described below.
Humidity is sampled alongside temperature every 2500 ms from the same cached
DHT frame. Non-finite or out-of-range humidity prints ERR and is not published.
Each humidity channel retains its own sensor ID and sample timestamp.

`event_time` is timezone-explicit UTC with microsecond formatting, captured
when the room sensor is read, not when the message reaches the laptop.
Temperature and gas samples are not simultaneous. Subsecond formatting does
not claim microsecond sensor accuracy. The backend records clock skew for timestamps up to two seconds ahead and rejects larger offsets;
keep the laptop and ESP32 clocks synchronized.

Message IDs combine node ID, a random 128-bit boot identifier and an increasing
sequence. MQTT retransmissions retain the original payload, ID and timestamp.
Already queued timestamps are not published again as new points, including
after a backwards clock correction. `replayed` is omitted (defaults false);
there is no MicroSD replay implementation.

A separate `heartbeat` diagnostic is queued approximately every 2 seconds so node
liveness is distinct from sensor validity. Invalid DHT readings and MQ readings
that are invalid or still recovering from a confirmed fault are omitted. They
are never substituted with zero/clear. Samples taken before clock sync or older
than six seconds are also omitted. DHT22 faults are reported explicitly in temperature_state diagnostics with null
readings; other sensor channels retain their existing stale-timeout behavior
(default 180 seconds). Offline diagnostics remain last known.

## Connection and delivery behavior

MessageSender runs socket/TLS publication in a separate FreeRTOS task. The sensor
loop uses bounded zero-wait mailboxes; connection epochs discard stale frames.
MQTT reconnects every 2 seconds, with the existing 20-second network timeout.
LittleFS stores up to 32 pending events; at least 16 admission slots are reserved
for priority-1 traffic. Stable selection sends all pending priority 1 before 2/3,
FIFO within each class. Matching post-commit application receipts alone remove
messages; retries retain immutable IDs. Sparse disconnected temperature snapshots
are stored once per minute; ordinary live diagnostic telemetry is best effort.
Filesystem errors preserve banks and never cause automatic formatting. See
OBJECTIVE2.md for full/recovery behavior and physical timing limitations.

Serial Monitor at 115200 baud reports:

- `MQTT: waiting for UTC synchronization...`
- `MQTT: connected using TLS and node credentials.`
- `MQTT: queued 3/3 sensor readings on cems/NODE001/messages`
- `MQTT: broker acknowledged packet ...`

An acknowledgment proves broker receipt, not backend acceptance or dashboard
display. A status line every 15 seconds shows Wi-Fi, UTC and broker state.

On failure, `MQTT error:` lines include Wi-Fi status, RSSI (dBm), available
heap (bytes), and the error category. Transport errors include the ESP-TLS
code/name, TLS stack code, certificate verification flags and socket errno/text.
Broker refusals instead print the connection return code. Zero-valued transport
fields mean no specific error was recorded in that field. Upload the updated
sketch, open Serial Monitor at 115200 baud, and capture all `MQTT error:` lines
plus the preceding transport messages when a failure occurs. Credentials are
not printed. These diagnostics do not change reconnect timing or sensor control.

## Receiving and checking

See [broker setup](../backend/BROKER.md). Run the server (it now starts MQTT ingestion automatically):

```powershell
python backend/server.py
```

The server starts MQTT ingestion automatically. Do not also start
`mqtt_ingest.py`, since a duplicate client ID causes disconnects. Server logs
are in ignored `backend/data/server.stdout.log` and `server.stderr.log` when
started hidden. Restart the server after reboot; the temporary hotspot broker
also needs restarting.

Open http://127.0.0.1:8765/#sites/SITE001 and refresh after a publishing cycle.
Other unsampled conditions remain unknown. Device Trends requires InfluxDB.

Validation: firmware compiled for `esp32:esp32:esp32` using Arduino 3.3.11.
The actual firmware JSON format was sent over the local TLS broker into the
backend validator using a temporary database. Both temperature and smoke
channels were accepted; repeating a message was deduplicated. The real
subscriber's TLS socket was established. No firmware upload or physical
ESP32 MQTT delivery test was performed for this change.

## Node-generated alerts and backend receipts

`NodeAlerts.cpp` evaluates temperature, smoke and power on the ESP32, not the server.
Local fan control follows the shared confirmed alarm or sensor-fault safety,
independently of network/UTC availability.
The dashboard already displays accepted ACTIVE/ACKNOWLEDGED alerts and removes
RESOLVED alerts from its active list; no synthetic live alerts were inserted.

- Temperature: median of the latest five valid DHT22 samples, sampled every
  2 seconds, must remain above the configured high limit (27 C default) for
  10 seconds before a CRITICAL alert (priority 2). Invalid samples reset evidence
  and cannot resolve an alarm. See OBJECTIVE4.md for startup/gap handling.
- Recovery: filtered temperature at or below configured limit minus the
  configurable margin (1 C default) for 10 seconds. Intermediate or invalid
  readings interrupt recovery. Confirmed heat retains automatic fan demand; a valid explicit five-minute manual lease takes precedence.
- Smoke: after the configured MQ-2 startup warm-up (currently a 60-second
  presentation trial, originally 5 minutes), the one MQ-2 uses its existing
  Rs/Ro detection threshold below 4.0 for 3 seconds and clears above 4.5 for
  3 seconds. Warm-up emits no new smoke telemetry or transitions; existing
  queued events still replay. See README.md for Serial status and testing.
  Sustained detection produces
  CRITICAL (priority 1); no second-sensor warning stage is required. Invalid
  readings preserve latched smoke/buzzer state and cannot resolve an alert.
- Thresholds and calibration are prototype settings, not measured hazard
  accuracy. Each room validates itself; no cross-room agreement is performed.
- Power: confirmed mains loss produces CRITICAL POWER_LOSS (priority 1);
  confirmed restoration resolves the same episode. Repeated samples do not
  open duplicate alerts.
- LittleFS journal version 4 imports NVS version 1/2/3 episodes and pending events
  without changing their IDs or timestamps.
  Old paired-sensor alert messages remain historical; an existing warning can
  escalate under the new temporal rule, while valid sustained clearance resolves
  the prior episode. Pending events are preserved across firmware updates.
- Humidity outside the configured band produces a sustained WARNING. Sensor
  fault and fan alerts are not emitted. Dashboard threshold edits now configure
  firmware thresholds through the duplex contract below. Alarm-evaluation
  records are not emitted; the dashboard cannot infer timer evidence from a
  single current observation.

Alerts use topic `cems/<node_id>/messages`, QoS 0/no retain, immutable message_id,
node_id and alert_id, and original event_time (or explicit clock_quality=unknown
and event_uptime_ms). Types are HIGH_TEMPERATURE/SMOKE/POWER_LOSS/HUMIDITY_OUT_OF_RANGE.
Resolution references the same alert_id; operator acknowledgment is review.
LittleFS stores active episodes and pending JSON envelopes with CRC-checked,
alternating checkpoints. Lower numerical priority is sent first, stable FIFO
within each class. Retries are every 2 seconds; backend post-commit receipts on
`cems/<node_id>/receipts` (QoS 1/no retain) remove matching records durably.
Identical retries receive another receipt without another database/dashboard row.
Full/corrupt/unavailable storage produces diagnostics and preserves committed
records. No committed event is evicted; unadmitted transient events can be lost
at capacity. See OBJECTIVE2.md for first-use provisioning, recovery and limits.

For authenticated TLS mode, the node ACL must permit reading its own receipts
and the backend ACL must permit writing `cems/+/receipts`, in addition to the
existing message permissions. The temporary anonymous hotspot broker needs no
ACL change. Receipts inherit the connection's authentication guarantees.

Build/upload using node/README.md. After upload, monitor for `Alerts: ...
transition queued`, `sent pending event`, and `backend stored event` at 115200.
No physical alert trigger/recovery verification is claimed from compilation.

## Remote threshold configuration

The node now subscribes to its own `cems/<node_id>/config` retained topic and
publishes application acknowledgments on `cems/<node_id>/config/ack`. See
[the duplex contract](../backend/API.md#duplex-threshold-configuration-schema-6)
for JSON fields, units, revisions, validation, error handling and recovery.
Configuration is copied out of the MQTT callback into a bounded mailbox;
validation, NVS writes and alert-timer resets run in the main sampling task.
The last accepted settings survive reboot and network loss. Upload the updated
sketch before expecting acknowledgments; old firmware only sends telemetry.

Authenticated ACLs must allow the node to read its own `/config` and write
its own `/config/ack`. The backend must write `cems/+/config` and read
`cems/+/config/ack`. Keep per-node isolation. Temporary anonymous hotspot mode
requires no ACL edits, but provides no publisher authentication; use the TLS
setup for authenticated remote configuration. Never subscribe to other nodes'
configuration topics. Remote threshold changes affect temperature fan control
and sustained temperature/humidity alerts; separate actuator topics provide bounded fan/buzzer overrides.

Temperature/humidity values are runtime settings rather than Config.h alert
constants. Current defaults are 27 C / 40-55 %RH, not older examples elsewhere
in this document. Humidity alerts are WARNING, priority 2, with type
HUMIDITY_OUT_OF_RANGE. LittleFS journal version 4 imports and preserves older NVS pending events.


## Five-minute controls and manual smoke reset

Current policy: [MANUAL-OVERRIDES-SMOKE.md](../MANUAL-OVERRIDES-SMOKE.md). Manual fan/buzzer
ON/OFF lasts 300 seconds and leaves alerts unchanged. MQ-2 alarms remain latched
until explicit device-confirmed reset; the dashboard distinguishes Silence (5 min)
from Clear smoke alarm & stop buzzer. Migration 011 adds reset tracking; the
clear API returns `clear_pending: true` while waiting for device confirmation.
See the policy for topic fields, UTC timestamps, identifiers, errors and validation.
