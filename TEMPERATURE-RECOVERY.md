# Temperature Critical → Warning recovery

This revision adds a cooling Warning stage while preserving the existing filter,
threshold, initial confirmation, full-recovery timer and local cooling safety.
It supersedes the earlier rule that held Critical until complete recovery.

Let T be the site's existing configured temperature limit. Both sites currently
use T = 28.5 °C; the default firmware value remains unchanged. All comparisons use
the median of five valid samples, sampled every two seconds, rather than a single
displayed raw value.

| Transition | Rule at the current site limit |
|---|---|
| Normal → Warning | Filtered temperature > 28.5 °C starts initial validation. |
| Warning → Critical | Above 28.5 °C continuously for 10 seconds. |
| Initial Warning → Normal | At or below 28.5 °C before Critical confirmation. |
| Critical → cooling Warning | Filtered temperature at or below 28.5 °C, with a complete valid five-sample window. |
| Cooling Warning → Critical | Filtered temperature rises above 28.5 °C again while the confirmed heat latch remains active. |
| Cooling Warning → Normal | At or below 27.5 °C continuously for 10 seconds. |

The cooling Warning comparison does not add a new timer: median filtering remains
effective, while the original 10-second full-recovery timer remains unchanged.
If cooling crosses straight below 27.5 °C, it displays Warning during that timer.
Cooling Warning can remain indefinitely in the 27.5–28.5 °C hysteresis band.
Reheating restores Critical immediately on the filtered comparison because the
previously confirmed heat latch has not yet cleared. Initial heating still needs
the existing 10-second confirmation.

The fan safety latch (`TemperatureAlarm.active`) remains true throughout cooling
Warning. Automatic cooling demand continues until full recovery. The later
five-minute manual override policy allows explicit OFF during its lease; see
[MANUAL-OVERRIDES-SMOKE.md](MANUAL-OVERRIDES-SMOKE.md). Smoke/buzzer, PC817, humidity display-only policy,
calibration and all pin assignments remain unchanged. Faults or incomplete fresh
windows retain Critical for an already latched hazard; invalid data cannot prove
recovery. Faults, sampling gaps, threshold updates and rollover retain their
existing timer/reset behavior.

## Firmware, transport and persistence

`TemperatureAlarm.h` exposes `warningRecovery()` and `severity()`. Its existing
heartbeat fields now carry `status: RECOVERING`, `severity: WARNING`, `active: true`
during the cooling Warning stage. Other states and fields are unchanged.

`NodeAlerts` uses persistent temperature level 3 for cooling Warning, distinct from
level 1 (initial pending Warning) and level 2 (Critical). Restoring level 3 after
reset restores the heat safety latch. The existing journal structure/version and
immutable queued payloads remain unchanged. Each severity transition closes the
old episode and opens the new episode through the existing atomic checkpoint.
Temperature open/close records stay at delivery priority 2 with FIFO, receipts,
retries, deduplication, capacity and reserved slots unchanged.

The backend accepts RECOVERING only with active=true, WARNING severity and valid
temperature values. Existing devices' ALARM/CRITICAL, PENDING/NONE or WARNING,
NORMAL/NONE and fault combinations remain accepted. The diagnostic table already
stores status as unrestricted text, so no migration or historical rewrite is needed.
The dashboard renders the cooling temperature amber and names the diagnostic state
Cooling — recovery warning. Matched temperature episode closures are labelled
Severity changed to Warning/Critical, distinguishing a severity transition from
full recovery. For multiple nodes, a Critical temperature report still
outranks another node's cooling Warning.

## Verification and deployment

- 72 backend tests passed, including valid and inconsistent recovery diagnostics.
- 41 frontend tests passed, including amber recovery readings with the heat latch active.
- 12 production temperature-filter tests passed, including Critical → Warning →
  Critical → Warning → Normal, unchanged fan interlocks, faults and fresh windows.
- Replay evaluation test passed.
- 19 production queue scenario groups passed, including cooling-Warning reboot
  persistence and priority-2 episode ordering; 1,790 interrupted-write boundaries.

Commands:

```powershell
python -m unittest discover -s backend/tests -q
node --test frontend/tests/*.test.cjs
node --test node/tests/temperature.test.cjs
node --test node/tests/evaluate.test.cjs
```

Changed files: `node/EnvironmentalMonitor/TemperatureAlarm.h`, `NodeAlerts.cpp`,
`NodeAlerts.h`, `Telemetry.cpp`; `node/tests/temperature_runner.cpp`,
`build_runner.cjs`, `temperature.test.cjs`, `objective2_runner.cpp`,
`deploy_temperature_recovery.py`, `observe_temperature_recovery.py`; `backend/store.py`,
`backend/tests/test_temperature_state.py`; `frontend/live.js`,
`frontend/tests/live.test.cjs`; this report, SEVERITY-REVISION.md, node/OBJECTIVE4.md, node/MQTT.md, backend/API.md, frontend/DESIGN.md and frontend/README.md.

Both ESP32s require the new application firmware for physical transitions to change.
Compilation and host tests alone do not establish physical heating/cooling behavior.
Deployment status and readback evidence are recorded below as devices are updated.


### NODE002 deployment

NODE002 was updated on COM4 after live serial identification and a matching MAC
check (b0:cb:d8:c9:cd:14). Its final build used 1,210,537 bytes program storage (92%)
and 120,132 bytes global RAM (36%). A complete 4 MiB backup preceded the application-only
write. Full readback matched the expected image; all bytes outside the application
erase range, including NVS and LittleFS, matched the backup. The backend was backed
up and restarted before deployment to enable RECOVERING diagnostics.

The node rebooted, resumed advancing real readings, and completed MQ-2 warm-up.
Its observed temperature remained Normal around 27.7–27.8 °C during startup; a
controlled heating/cooling transition was not performed. Evidence is under
`node/evaluation/temperature-recovery-20261122/node002/`.

### NODE001 deployment and completion

NODE001 was then identified on COM4 and MAC-checked as 1c:c3:ab:c2:7d:d8. Its final
build passed with the same 1,210,537-byte program and 120,132-byte RAM usage.
The complete 4 MiB backup, application-only write, expected-image comparison and
preserved-partition verification passed before reboot. Its settings and pending
message storage were preserved exactly at readback. The node resumed advancing real
temperature reports around 27.8–27.9 °C and completed MQ-2 warm-up. Evidence is in
`node/evaluation/temperature-recovery-20261122/node001/`.

Both nodes now carry the recovery-transition firmware. All 144 pre-update alert
records retained their immutable event fields, and site settings remained unchanged.
The current 28.5 °C / 27.5 °C transition boundaries passed production-code host tests;
the observed hardware temperatures stayed Normal, so no controlled physical
Critical → Warning cooling experiment is claimed. Final telemetry and image checks
are recorded in `node/evaluation/temperature-recovery-20261122/completion.json`.
Refresh an already-open dashboard to load the updated recovery labels and colors.
