> Recovery-margin deployment complete (20 November 2026): **both NODE001 and NODE002 now have the 1 °C build**, uploaded individually on COM5 with written-data verification and resumed dashboard telemetry. Their saved limits remain configurable; both were 28.5 °C at verification, giving 27.5 °C recovery for 10 continuous filtered seconds. See [Objective 4](OBJECTIVE4.md). Earlier pending-upload notes below are historical checkpoints.

> 1 °C recovery-margin deployment: **NODE002 uploaded and verified on COM5 on 20 November 2026**; NODE001 is still pending this revision. NODE002 retained its saved 28.5 °C limit (27.5 °C recovery). See [Objective 4 deployment evidence](OBJECTIVE4.md#node002-deployment--20-november-2026).

> Temperature recovery revision (20 November 2026): the source now uses a **1 °C** hysteresis margin with the existing 10-second filtered recovery confirmation. This revision needs the matching application uploaded to each board; previous deployment records below describe their earlier builds. Automatic overheating/fault demand remains active; the later five-minute explicit manual lease takes precedence. See [OBJECTIVE4.md](OBJECTIVE4.md#recovery-margin-revision--20-november-2026).

> Objective 2 (19 November 2026): see [OBJECTIVE2.md](OBJECTIVE2.md) for the current LittleFS queue, explicit filesystem provisioning, sender task, priority/receipt contract, compile/upload commands and A–G demonstration. Internal flash permanently replaces microSD. New power-loss alerts are CRITICAL/priority 1. Older NVS/FIFO descriptions are superseded by that guide. Hardware delivery/power-cycle acceptance is not established by compilation.

# ESP32-WROOM-32D monitoring firmware

The main sketch integrates one DHT22 per room and fan control with the
MQ-2/MCP3008 calibration test in `test/MQ2/mq2Cali.ino/mq2Cali.ino.ino`.
The user-supplied test defines the current gas circuit and calibration.
LCD and UART2/NOC remain disabled. PC817 power sensing is enabled. USB diagnostics
use 115200 baud. MQTT telemetry follows the existing backend contract;
see [MQTT.md](MQTT.md) for setup, fields and delivery limitations.

## Wiring

GPIO numbers refer to the ESP32, not physical module pins.

| Signal | GPIO / channel | Connection |
|---|---|---|
| DHT22 #1 DATA | 26 | Pull-up to 3.3 V |
| Fan relay input | **32** | Active HIGH; moved from GPIO18 |
| TMB12A05 transistor driver input | **33** | Active HIGH, configurable in `Config.h` |
| MCP3008 CS | 5 | Matches MQ2 test |
| MCP3008 CLK | 18 | SPI clock; disconnect fan from this pin |
| MCP3008 DOUT | 19 | SPI MISO; formerly reserved for disabled buzzer |
| MCP3008 DIN | 23 | SPI MOSI |
| MQ-2 #1 AO | MCP3008 CH0 | Through test circuit's voltage divider |
| LCD SDA / SCL (disabled) | 21 / 22 | Reserved |
| PC817 power sense | 27 | Pin 4 collector; 10 kOhm pull-up to ESP32 3V3 |
| UART2 RX / TX (disabled) | 16 / 17 | Reserved |

Move the fan relay signal wire from GPIO18 to GPIO32 before running either
main firmware or `test/FanTest`. Use a 3.3 V compatible relay/driver, an
appropriate fan supply and shared signal ground; never drive a fan directly
from GPIO. The buzzer cannot reuse GPIO19 while SPI is active.

The user specified a **TMB12A05 active buzzer**. Its
[Huaneng datasheet](https://www.rcscomponents.kiev.ua/datasheets/TMB12A05_.pdf)
rates it at 5 V DC and up to 30 mA. Use a transistor driver, not direct GPIO
power. Proposed wiring (GPIO33 is the firmware default):

- Buzzer positive to +5 V; buzzer negative to an NPN transistor collector.
- Transistor emitter to ground; ESP32 and 5 V supply grounds connected.
- GPIO33 through a 1 kOhm resistor to the transistor base; add 10 kOhm from
  base to emitter to keep it off while the ESP32 resets.
- Use an NPN rated for the load (for example 2N2222); check its actual pinout.
  Fit a flyback diode across the buzzer, cathode to +5 V and anode to collector.

The buzzer has its own oscillator, so no PWM/tone library is needed. HIGH
turns the proposed driver on. `buzzerActiveLevel` can be changed to `LOW` if
using a separate active LOW driver module. Confirm wiring before upload.

The copied MQ circuit assumes MCP3008 VREF = 3.30 V, MQ supply = 5.00 V,
load resistance = 1.0 kOhm and a divider with 10 kOhm on top and 20 kOhm
to ground (reconstruction gain 1.5). Verify the actual ADC input stays within
its electrical limits; these constants describe the supplied test circuit.
MQ heaters need their appropriate supply. GPIO5 retains the test's CS wiring;
check board boot behavior with the attached circuit.

## Implementation and behavior

- PC817 pin 1 connects through 2.2 kOhm (1/4 W) to monitored +12 V;
  pin 2 connects to that supply's negative. Pin 3 connects to ESP32 GND.
  Sense the incoming low-voltage DC rail before the fan control and before
  any backup switchover. Never connect this circuit directly to mains.
- Power is sampled every 50 ms (other sensor work can delay polling).
  HIGH means supply absent, LOW means present. Both startup and subsequent
  changes require 250 ms of consistent sampled state. Shorter pulses may be
  ignored; transitions between samples cannot be detected. No blocking delay
  is added. An open sensing circuit also reports power lost; this input cannot
  distinguish wiring failure from an outage or measure voltage.
- Serial reports `Power: CHECKING` until qualified, then `LOST` or `PRESENT`,
  plus an immediate message for each confirmed change. A known outage produces
  `BLACKOUT` unless the existing gas status takes precedence. Fan and buzzer
  policies remain temperature and smoke controlled respectively.
- Keep the ESP32 powered independently for the outage demo. If using USB,
  disconnect its external converter 5 V feed to avoid joining power outputs.
  The 10 kOhm pull-up must use ESP32 3V3. The internal pull-up is also enabled.
  Keep the network powered for remote reporting. This does not implement or
  verify automatic battery switchover.

- `EnvironmentalMonitor.ino` schedules sensors, fan control and serial reporting.
- `Config.h` contains GPIO assignments and scheduling intervals.
- `Monitor.h` handles temperatures in C, temperature faults and fan control.
- `Mq2.h` / `Mq2.cpp` contain the integrated SPI reader, calibration and gas
  validation logic. `Lcd.h` / `Lcd.cpp` are retained for later use.
- DHT sampling and reporting run every 2000 ms. Fan ON if room temperature
  exceeds the saved temperature limit (27 C default) or the DHT fails, including initial stabilization. Invalid
  temperature readings report `ERR`.
- MQ polling runs at a target interval of 500 ms. Each channel averages 20
  ADC samples with 2 ms between samples (about 40 ms for the single channel).
  Reads are bounded; DHT reads and reporting can delay a scheduled poll.
- Calibration preserves clean-air Rs values of 60.4 kOhm (prototype default; calibrate each physical MQ-2 separately) and
  Ro = clean-air Rs / 9.83. Rs is reported in kOhm and Rs/Ro is unitless,
  not ppm. Calibration and prototype thresholds remain in `Mq2.cpp`.
- Gas latches below Rs/Ro 4.0 for 3000 ms and clears above 4.5 for 3000 ms.
  Invalid readings reset pending gas confirmation/clearing, preserving an
  already latched detection until valid readings clear it.
- Averaged ADC <= 2, reconstructed voltage <= 0.001 V, or voltage >= 5 V
  is invalid. Invalid readings for 3000 ms confirm a fault; valid readings
  for 3000 ms clear it. This is the test's fault heuristic, not complete
  detection of every wiring or ADC failure.
- Gas states show pending temporal confirmation, sustained detection, sensor
  fault, and latched detection with sensor fault.
  Gas conditions take priority in overall `Status`; temperature readings,
  fault flag and cooling command are still reported independently.
- The fan remains temperature-controlled. The buzzer sounds continuously when
  the MQ sensor latches gas/smoke after the existing 3000 ms confirmation.
  It starts OFF and updates after each MQ poll, independently of Wi-Fi, MQTT,
  UTC synchronization and alert storage. It stops when the detection latch
  is clear (the sensor must exceed Rs/Ro 4.5 for 3000 ms).
  Invalid readings preserve an existing alarm; a sensor fault alone does not
  start the buzzer. This single-sensor audible warning is a prototype policy;
  node alerts now use single-sensor temporal severity rules.
- MQ-2 startup suppression lasts `Config::MQ2_WARMUP_MS` (currently 60000 ms /
  60 seconds for the supervisor-requested presentation trial; originally 300000
  ms / 5 minutes). The 60-second setting passed startup captures on both nodes;
  the user also reported a cold NODE002 startup with the buzzer off.
  `Mq2::begin()` starts an unsigned `millis()` elapsed timer on every ESP32 boot,
  because heater power is not switched or verified. `Mq2::poll()` continues raw
  ADC diagnostics but discards startup detection/fault evidence. `reading()`
  returns unavailable, so no new smoke telemetry, smoke alert or resolution is
  generated during warm-up. `smokeAlarm()` stays false. At expiry, all temporary
  samples/timers are reset and `MQ2 READY` prints once; detection requires a
  fresh 3000 ms confirmation. The completion flag prevents re-entering warm-up
  on later `millis()` rollovers. No blocking warm-up delay is added; the existing
  ADC averaging delays and loop yield are unchanged.
- Existing persisted alerts and pending deliveries are retained and may replay
  during warm-up; these are historical events, not new startup detections.
  The existing manual buzzer ON command remains available. AUTO buzzer stays
  off during warm-up; confirmed smoke latches the automatic buzzer demand afterwards; explicit five-minute silence leaves its alert latched.
  Active-HIGH GPIO33 is preloaded LOW using ESP-IDF `gpio_set_level()` before
  Arduino output mode, then explicitly written inactive again. This replaces
  the previous pre-mode `digitalWrite()` calls, which Arduino ESP32 3.x rejected
  for GPIO32/33. Firmware
  cannot control reset-time floating pins; the documented driver pull-down
  provides that hardware protection.
- Serial reports `WARMING_UP`, raw ADC and rounded-up remaining seconds at the
  existing 2500 ms reporting interval. Dashboard heartbeat currently carries
  temperature status only; its schema is unchanged. Smoke readings are omitted
  while warming, rather than falsely reporting clear. Other sensors, power
  alerts, MQTT and LittleFS store-and-forward continue normally.

### MQ-2 warm-up verification (NODE002 first, then NODE001)

Build NODE002 from the project root (installed CLI path on this laptop):

```powershell
& 'C:/Users/perie/AppData/Local/Programs/Arduino IDE/resources/app/lib/backend/resources/arduino-cli.exe' compile --config-file node/arduino-objective4.yaml --fqbn esp32:esp32:esp32 --build-path node/build-mq2-warmup-node2 --build-property 'build.extra_flags=-DCEMS_NODE_NUMBER=2' node/EnvironmentalMonitor
```

Upload only the matching application, retaining NVS and LittleFS. Verify board
identity before flashing. Repeat with node number 1 and a separate build path
only after NODE002 validation.

1. Restart the selected node; capture Serial at 115200 beyond warm-up. Verify AUTO
   buzzer OFF, raw readings/countdown every ~2.5 seconds and exactly one
   `MQ2 READY` after the configured duration from MQ initialization. Capture
   beyond 60 seconds for the current trial (beyond 5 minutes for 300000 ms).
   Confirm temperature,
   humidity, power sampling and connected MQTT continue throughout.
2. Check that no **new** SMOKE alert or clear smoke telemetry is generated
   during warm-up; historical queued events may still be delivered.
3. After READY, apply the usual controlled sensor test stimulus. A valid ratio
   below 4.0 continuously for 3 seconds must latch the buzzer and SMOKE alert.
   Remove stimulus; valid ratio above 4.5 for 3 seconds must clear both. Log
   actual ratios; smoke exposure alone does not prove threshold crossing.
4. Restart and verify the full warm-up starts again. Check fan/temperature and
   power alerts and offline delivery using the existing acceptance procedure.

Production MQ-2 host regression (fake ADC/clock, no hardware claim):

```powershell
& node/tests/.toolchain/ziglang/zig.exe c++ -std=c++17 -I node/tests/mq2-host node/tests/mq2_warmup_test.cpp -o node/tests/mq2_warmup_test.exe
& node/tests/mq2_warmup_test.exe
```

NODE002 initial 300000 ms validation, 20 November 2026: the build compiled for
`CEMS_NODE_NUMBER=2` (1210113 bytes program / 120132 bytes globals). The prior
application was backed up; esptool confirmed MAC `b0:cb:d8:c9:cd:14`, wrote only
the application at 0x10000 and verified its hash. A real 320-second reset capture
showed one `MQ2 READY` between the 300213 ms and 302707 ms Serial reports,
no buzzer-ON reports and no new smoke transition. LittleFS recovered with
`available=1`; Wi-Fi/UTC/broker remained ready. Dashboard snapshots showed
advancing temperature/humidity during warm-up, unchanged last-known smoke,
and fresh clear smoke telemetry after READY, with no new SMOKE alert IDs.
Evidence: `evaluation/mq2-warmup/node002-startup.log`, dashboard snapshots and
`node002-startup-result.json`. Production-code host tests passed warm-up,
fresh confirmation, clearance, fault handling, reboot and millis rollover.
The user confirmed the physical buzzer was silent during startup. A subsequent
physical MQ-2 stimulus passed confirmation, switched the buzzer ON and queued
SMOKE; recovery above the existing clear threshold switched it OFF and queued
resolution. The user confirmed it sounded and then stopped. The dashboard
stored/resolved the same episode `A-e04566b41d7b029c306e215c489108c3` (detection
uptime 467638 ms). See `node002-smoke-test.log` and the smoke-test dashboard
snapshots. Transient sender outbox saturation/reconnection occurred during this
test; durable alert/resolution delivery recovered. This does not establish
latency or long-term network reliability. NODE001 deployment is recorded below.
This check did not repeat outage/store-forward tests.

NODE002 60000 ms trial, 20 November 2026: compiled (1210109 bytes program /
120132 bytes globals), application-only upload hash verified, host tests passed.
A 90-second reset capture showed 24 warm-up reports, one `MQ2 READY` between
60203 and 62697 ms uptime, no buzzer-ON reports or new smoke transitions,
continued temperature/humidity and fresh smoke telemetry after READY. Dashboard
snapshots showed no new SMOKE episode. Evidence is kept separately under
`evaluation/mq2-warmup-60s/`; the previous five-minute image and evidence remain
under `evaluation/mq2-warmup/`. The user confirmed the MQ-2 stayed powered during
uploads, so this verifies a warm ESP32 restart, not a cold heater startup.
The physical smoke trigger/clearance test above used the five-minute build;
only the startup duration changed for this trial. NODE001 deployment follows
under the same 60000 ms setting while NODE002 cools for a later cold-start check.

NODE001 final 60000 ms build, 20 November 2026: compiled (1210121 bytes program /
120132 bytes globals), MAC `1c:c3:ab:c2:7d:d8`, prior application backed up,
application-only upload hash verified. Startup logs exposed Arduino ESP32 3.x
rejecting the old GPIO32/33 pre-mode writes; the final sketch uses ESP-IDF
output-latch preloading before output mode and explicit inactive writes after.
The laptop hotspot had turned off during the initial capture; restoring it
recovered Wi-Fi/MQTT without changing firmware network settings. The final
90-second capture showed 24 warm-up reports, one `MQ2 READY` between 60141 and
62635 ms uptime, no buzzer-ON reports or new smoke alerts, no GPIO32/33 startup
errors, connected MQTT and resumed smoke telemetry. The user confirmed silence
at startup and buzzer activation/clearance with the physical MQ-2 test. The
dashboard resolved episode `A-c9ed22d43d1b7eda89f2cccfd303e209` (detection uptime
299541 ms). Evidence: `evaluation/mq2-warmup-60s/node001-startup-result.json`,
Serial logs and dashboard snapshots. NODE002's matching final application update
is recorded below. Automated reset captures do not establish cold-heater timing.

NODE002 final 60000 ms build, 20 November 2026: compiled (1210121 bytes program /
120132 bytes globals), application-only upload hash verified on the matching
MAC. The final capture showed 24 warm-up reports, one `MQ2 READY` between
60182 and 62676 ms uptime, no buzzer-ON reports or new smoke transitions, no
GPIO32/33 initialization errors, connected Wi-Fi/MQTT, advancing temperature/
humidity and resumed smoke telemetry. Temperature cooling was commanded ON
during MQ-2 warm-up, confirming that the smoke guard did not inhibit that
automatic output. The user separately reported a cold NODE002 startup with
the buzzer off; this observation is distinct from the automated post-upload
reset capture. Evidence: `evaluation/mq2-warmup-60s/node002-final/`, including
the final application SHA256 in `node002-startup-result.json`. Both nodes now
run the 60-second guard and corrected inactive GPIO initialization. Physical
smoke detection/clearance was observed on both nodes during this session; the
NODE002 physical stimulus test preceded the final GPIO-only correction.

## Local serial output

Each block includes `Uptime` (unsigned milliseconds since boot), temperature
in C or `ERR`, `Cooling` and `Buzzer` (ON/OFF commands), `Temp fault` (0/1), and overall
`Status`. MQ1 identifies MCP3008 CH0 and reports
averaged `Raw` ADC counts (0-1023), `Rs` (kOhm) and `Rs/Ro` when valid, otherwise
`INVALID`; `Health` is HEALTHY/CHECKING/FAULT and `Gas` is DETECTED/NO.
`Gas status` reports the room MQ condition. Startup reports its Ro.
Readings are the latest samples and are not simultaneous. Uptime wraps after
about 49.7 days; serial reports the node ID but does not include UTC timestamps.
This human-readable diagnostic feed is not a backend API contract.

## Build, flash and monitor in Arduino IDE 2

1. In **File > Preferences > Additional Boards Manager URLs**, add
   `https://espressif.github.io/arduino-esp32/package_esp32_index.json`.
2. In **Boards Manager**, install **esp32 by Espressif Systems**.
3. In **Library Manager**, install **DHT sensor library by Adafruit** (1.4.6)
   and **Adafruit Unified Sensor** (1.1.15). `SPI`, `Wire` and `HardwareSerial` are
   included with the ESP32 board package. No LCD library is required.
4. Open `EnvironmentalMonitor/EnvironmentalMonitor.ino`.
5. Select **Tools > Board > esp32 > ESP32 Dev Module**, then select the actual
   USB serial port. For the assumed WROOM-32D 4 MB development board, choose
   **Flash Size: 4MB**, **PSRAM: Disabled** and **Upload Speed: 115200**.
6. Click **Verify** (checkmark) to compile, then **Upload** (right arrow) to flash.
   If automatic boot entry fails, hold BOOT while it says Connecting and release
   once writing begins.
7. Open **Tools > Serial Monitor** at **115200 baud**. UART2/NOC is currently disabled.

No PlatformIO configuration is required. Compilation and hardware validation
status are reported separately; the acceptance checks below require the board.

## Wi-Fi

`NodeNetwork.cpp` connects using the local ignored `Secrets.h`. For another
checkout, copy `EnvironmentalMonitor/Secrets.example.h` to `Secrets.h` and
enter a 2.4 GHz SSID and password. Do not commit credentials. Wi-Fi uses the
ESP32 board package; no additional library is needed.

Connection attempts time out after 15 seconds and retry after 30 seconds.
The loop continues sampling sensors and controlling the fan while disconnected.
Serial reports connection changes and the assigned IP, never the password.
`Telemetry.cpp` adds UTC synchronization and TLS MQTT publishing using the
ESP-MQTT client bundled with the installed ESP32 Arduino 3.3.11 package.
Physical Wi-Fi/MQTT connectivity has not been verified on the board.

## Compile and upload

From the project root (replace COMx with the actual board port):

```powershell
arduino-cli compile --fqbn esp32:esp32:esp32 node/EnvironmentalMonitor
arduino-cli upload --fqbn esp32:esp32:esp32 --port COMx node/EnvironmentalMonitor
arduino-cli monitor --port COMx --config baudrate=115200
```

If CLI is not on PATH, Arduino IDE bundles it at
`$env:LOCALAPPDATA/Programs/Arduino IDE/resources/app/lib/backend/resources/arduino-cli.exe`.

Validation: the integrated sketch compiled successfully with the installed
ESP32 Arduino toolchain using the compile command above.

## Hardware checks

Compilation does not verify hardware. Check the new fan wiring and polarity,
SPI readings against the standalone MQ test, MQ disconnection/recovery,
sustained single-sensor gas states, and confirmation/clear timing. Check DHT
failures still turn the fan on and gas activity does not change the temperature
control policy. No upload or physical-device testing was performed here.
Check buzzer OFF at startup, ON after the sensor confirms detection, still
ON if a detecting sensor disconnects, and OFF after valid sustained clearance.
Repeat smoke checks with Wi-Fi disconnected and verify the buzzer polarity.

PC817 checks: boot with 12 V present and absent; verify LOW/PRESENT and
HIGH/LOST respectively after confirmation. Disconnect and restore monitored
12 V while retaining ESP32 power; confirm Serial transitions and MQTT status.
Check short flickers do not change the qualified state, an unplugged collector
reports LOST, and switching only the fan does not report an outage. Repeat with
Wi-Fi disconnected to verify local sensing continues. Physical tests are pending.

## Humidity readings

One DHT22 per node supplies temperature and relative humidity every 2000 ms.
Serial reports Temperature and Humidity, or ERR on invalid reads. Each node
publishes three sensor channels every 5000 ms: TEMP01 (degrees C), HUM01
(%RH), and SMK01 (0 clear / 1 detected). Power uses a CRITICAL POWER_LOSS
alert on confirmed loss and a matching resolution on restoration, without
periodic power readings. See MQTT.md for durable delivery and startup behavior.
The two rooms do not validate each other's readings. Temperature alerts use
a median of five valid samples and 10 seconds above the remotely configured
limit (27 C default); recovery requires 10 seconds at or below that limit minus
1 C. See OBJECTIVE4.md for invalid-data handling and evaluation. Humidity outside the
configured band (40-55 %RH default) produces a WARNING after 60 seconds.
See MQTT.md for remote settings, persistence and recovery behavior.
Smoke uses the existing 3-second detection and clearance filters. The fan
follows confirmed temperature alarms and sensor-fault safety; the buzzer follows the latched smoke detection locally.

## Two independent room builds

The default `CEMS_NODE_NUMBER` is 1. In Arduino IDE, change its default in
Config.h to 2 for the second board. CLI can select the identity without editing:

```powershell
arduino-cli compile --fqbn esp32:esp32:esp32 --build-property "build.extra_flags=-DCEMS_NODE_NUMBER=1" node/EnvironmentalMonitor
arduino-cli upload --fqbn esp32:esp32:esp32 --port COMx node/EnvironmentalMonitor
arduino-cli compile --fqbn esp32:esp32:esp32 --build-property "build.extra_flags=-DCEMS_NODE_NUMBER=2" node/EnvironmentalMonitor
arduino-cli upload --fqbn esp32:esp32:esp32 --port COMy node/EnvironmentalMonitor
```

Compile and upload the matching build before switching identities. NODE001
uses N1_ channel IDs in SITE001; NODE002 uses N2_ IDs in SITE002. GPIO26 is
DHT data and MCP3008 CH0 is MQ-2 AO on both boards. GPIO25 and CH1 are unused.
Credentials remain in Secrets.h; authenticated mode requires the matching
node account for each board. Keep a board's identity stable while it has
persisted alerts; do not repurpose an existing alert journal for another node.

Backend migration 005 disables the second channels of these two nodes while
preserving their history. Room inventories have one temperature/humidity sensor and
one MQ-2; older inventory model labels may still say DHT11. Historical sample fixtures retain their original sensor arrangement.
The cost-driven temporal method supersedes proposal section 8.3.4's redundant
sensor agreement requirement. See OBJECTIVE4.md and evaluation/objective4/Report.md for measured synthetic
results; physical false-alarm and 30-second detection targets remain unverified.

## Bidirectional threshold configuration

Upload the updated sketch to enable `cems/<node_id>/config` subscriptions.
The node persists validated site thresholds, applies them to temperature fan
control and temperature/humidity alerts, and acknowledges the applied revision.
The dashboard displays pending or applied per node. See backend/THRESHOLDS.md
for source research and backend/API.md for the versioned delivery contract.
A successful build does not prove the connected board has been updated.

## DHT22 firmware selection

The main sketch now selects DHT22 in Config.h for both room builds. DATA stays
on GPIO26; connect sensor power to 3V3 and ground to ESP32 GND, with a DATA
pull-up to 3V3 if the module does not already provide one. Check the pin labels
on the actual sensor/module before connecting it. Read temperature and humidity
from one cached frame every 2000 ms, retaining the existing 5000 ms MQTT
publication interval and TEMP01/HUM01 IDs/units. No new Arduino library is
required. Existing dashboard inventory labels/history are not proof that the
physical sensor has been replaced. Compile/upload using the commands above;
a physical DHT22 read and disconnection/fan fail-safe check remain necessary.

## Remote fan and buzzer controls

RemoteActuators.cpp handles persisted, revisioned MQTT commands for the fan and buzzer. Manual ON/OFF expires after five minutes and takes precedence during its lease; AUTO uses local temperature/fault demand and the persistent smoke latch. Reports describe commanded GPIO output, not physical feedback. See ../backend/ACTUATORS.md for the full contract and manual compilation/upload checks. Both boards received the current application on 23 November 2026; full-flash readback and live command acknowledgments passed. Physical output/smoke challenge validation is not claimed. See ../MANUAL-OVERRIDES-SMOKE.md.
