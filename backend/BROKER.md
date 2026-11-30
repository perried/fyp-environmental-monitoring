# Laptop MQTT broker

This setup uses the native Windows Mosquitto service, separately from Docker.

## Current temporary hotspot mode

The ESP32 now uses anonymous, unencrypted MQTT at `192.168.137.1:1883`.
The backend's local `.env` uses `127.0.0.1:1883` with empty `MQTT_USERNAME`,
`MQTT_PASSWORD`, and `MQTT_TLS_CA`. The previous environment is backed up in
ignored `backend/data/mqtt-env-before-hotspot.backup`.

`mosquitto-hotspot.conf` runs a separate temporary broker bound only to the
hotspot address and localhost. Anyone on the hotspot can publish or subscribe;
use this mode only for the current local test. The TLS service on 8883 remains
available, but these clients now use the temporary broker. Messages do not cross
between the two brokers. This mode has no disk persistence.

Enable the laptop hotspot, then run from the project root in separate terminals
(do not start duplicate brokers or ingestion clients):

```powershell
& 'C:/Program Files/mosquitto/mosquitto.exe' -c backend/mosquitto-hotspot.conf
python backend/server.py
```

Allow the device connection once from **Administrator PowerShell**:

```powershell
New-NetFirewallRule -DisplayName 'CEMS-MQTT-Hotspot' -Direction Inbound -Action Allow -Protocol TCP -LocalPort 1883 -LocalAddress 192.168.137.1 -RemoteAddress 192.168.137.0/24 -Profile Any
```

The automation session could not create this rule (Windows access denied).
The temporary broker and combined dashboard/ingestion server run hidden for this session;
their logs are in `backend/data/hotspot-broker.*.log` and `backend/data/server.*.log`.
They do not restart automatically after reboot. UTC/NTP is still required for
valid telemetry timestamps. Topic, payload, QoS and validation are unchanged.

Verified locally: anonymous QoS 1 publish through `192.168.137.1:1883`, broker
acknowledgment and delivery to a localhost subscriber. The backend subscriber
has an established connection to port 1883. The diagnostic topic was outside
the ingestion namespace, so no synthetic telemetry was added. Firmware compiled
for `esp32:esp32:esp32`; no upload or physical ESP32 delivery was verified.

To restore authenticated TLS, stop the temporary broker and subscriber, restore
the saved backend environment, set both `mqttUseTls` and `mqttUseAuthentication`
to `true` in firmware `Config.h`, and set `Secrets.h` to port 8883 with a broker
address covered by its certificate. Rebuild/upload and restart ingestion.
Remove the temporary firewall rule with
`Remove-NetFirewallRule -DisplayName 'CEMS-MQTT-Hotspot'`.

The sections below describe the original TLS setup, not the temporary mode.

## Connection settings

- MQTT over TLS: `192.168.10.88:8883` (current laptop Wi-Fi address).
- Backend address: `127.0.0.1:8883`.
- Proposed first physical node ID: `NODE001`.
- ESP32 username: `cems-node-001`; may publish only `cems/NODE001/messages`.
- Backend username: `cems-backend`; may subscribe to `cems/+/messages`.
- Anonymous access is disabled. No plaintext MQTT listener is configured.
- Firewall rule `CEMS-MQTT-TLS` allows TCP 8883 from the local subnet.

Generated passwords are in `%LOCALAPPDATA%/CEMS/Mosquitto/credentials.json`.
The backend's ignored `.env` contains its MQTT credentials and CA path.
Do not commit these files or copy backend credentials onto the ESP32.

The ESP32 needs the node credentials and public CA certificate at
`%LOCALAPPDATA%/CEMS/Mosquitto/certs/ca.crt`. Never copy `ca.key` or `server.key`
onto a device. Firmware must verify the server certificate and synchronize
its clock before using TLS. The server certificate covers localhost,
127.0.0.1, the laptop hostname and 192.168.10.88. If the laptop IP changes,
update the device address and reissue the certificate for the new IP, or use
a resolvable hostname included in the certificate. A router DHCP reservation
can keep the laptop address stable.

## Service and files

Mosquitto installs in `C:/Program Files/mosquitto`. Active configuration:
`C:/Program Files/mosquitto/mosquitto.conf`. Data, hashed passwords, certificates,
ACLs and logs are under `%LOCALAPPDATA%/CEMS/Mosquitto`, restricted to the current
user, Administrators and SYSTEM. The service starts automatically with Windows.
The laptop must remain awake and reachable from the ESP32 network.

```powershell
Get-Service mosquitto
Get-NetTCPConnection -LocalPort 8883 -State Listen
Get-Content "$env:LOCALAPPDATA/CEMS/Mosquitto/broker.log" -Tail 30
# Administrator PowerShell, after configuration changes:
Restart-Service mosquitto
```

## Verification

```powershell
python "$env:LOCALAPPDATA/CEMS/Mosquitto/verify_broker.py"
```

This verifies TLS, a non-retained QoS 1 publication from the node account to
the backend account, and rejection of anonymous connections, wrong passwords
and cross-node publication. It does not register a node or store telemetry.
An active ingestion subscriber will reject the diagnostic test payload.
A same-laptop LAN-address check does not prove remote ESP32 reachability.

Verified on 24 September 2026: automatic Windows service running, port 8883
listening, local-subnet firewall rule enabled, TLS/QoS 1 publish-subscribe
passed, and unauthorized connections and cross-node publications rejected.

## Start dashboard ingestion

From the project root, in separate terminals:

```powershell
python backend/server.py
```

Open http://127.0.0.1:8765/. Register the real site/node/sensors before sending
telemetry; follow `API.md` for payloads. Firmware publishing is now implemented;
see [node/MQTT.md](../node/MQTT.md). InfluxDB is separate and needed for device history, but not
for latest readings in SQLite.

## Installation

Source: [official Mosquitto Windows download](https://mosquitto.org/download/).
The local `install-broker.ps1` installs Mosquitto, hashes generated passwords,
copies the configuration, creates the firewall rule and enables the service.
Its result is saved to `setup-result.txt` in the local broker folder.
