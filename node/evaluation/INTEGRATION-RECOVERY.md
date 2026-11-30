# Two-node integration — NODE002 inherited-state recovery

20 November 2026, Africa/Blantyre. User confirmed NODE001 on VIN and NODE002
on USB, then authorized backup and recovery. Power sources are user observations.

## Fault and recovery

NODE002 connected successfully to Wi-Fi, UTC and MQTT but repeatedly published
a resolution referencing an alert owned by NODE001. The backend correctly
rejected it. Firmware drains durable events before live telemetry, so seven
pending events blocked fresh SITE002 readings. Stored episode references also
included NODE001 temperature (inactive) and humidity (active) identities.
The evidence proves inherited state; the copying mechanism was not established.

After Arduino Serial Monitor released COM5, diagnostics confirmed NODE002 and
seven pending records. Automatic download entry failed without any flash write.
The user put the USB board into download mode using BOOT/EN. A full 4,194,304-byte
backup identified the expected board MAC and the default partition layout. App0
matched the existing room-2 clock-sync build. Backups and private extracted state
remain local under `integration/node002-recovery/`, whose `.gitignore` excludes
all contents. No credentials or flash images were uploaded.

The offline recovery validates checkpoint lengths, version, event layout and
CRCs, selects the newest generation, and independently checks episode ownership
against the production database read-only. It archives the invalid resolution
and the two inherited episode references. Only those references are cleared;
NODE002's own active state and six pending envelopes are retained byte-for-byte.
The humidity algorithm then qualifies a new episode from current sensor readings.
No receipt was forged, no wrong-node event was accepted, and no historical alert
was reassigned or fabricated.

The first candidate removed only the resolution; additional ownership review
identified the inherited humidity reference. Only the revised v2 candidate was
written. Both candidates and their manifests remain in the evidence folder.
Repacking/extracting the v2 image preserved every file's expected bytes. All six
retained envelopes passed the real backend ingestion code in priority/FIFO order
against an isolated SQLite backup before the device write.

Only the filesystem partition, offset `0x290000`, length `0x160000`, was written.
A complete flash readback before application restart matched the exact expected
image: repaired filesystem plus every other original byte. Firmware, NVS,
credentials, bootloader, partition table, alternate app and coredump partition
were unchanged. Original firmware restarted after this verification.

## Observed results

- All six retained message IDs were committed once each by the live backend.
  Priority-1 records preceded the routine telemetry record.
- Serial reported `acked=6 rejected=0 queue=0 available=1`, with
  `Wi-Fi=UP UTC=READY broker=UP` and continuing sensor publication.
- The foreign resolution remained unaccepted. The original NODE001 alert was
  unchanged by this recovery.
- A new humidity alert was recorded under NODE002's own new ID, demonstrating
  recovery from the inherited active humidity reference.
- Three database checks five seconds apart showed advancing receipts for
  NODE001 → SITE001 and NODE002 → SITE002; maximum receipt age was 1.309 seconds.
  Chrome Remote Sites showed both rows Live with separate real readings.
- NODE002 reported smoke clear and power lost. This is the PC817 monitored-supply
  state while USB powers the board; it is independent of MQTT connectivity.
  Humidity exceeded the existing site limits. Live does not mean within limits.

## Commands and evidence

From the repository root, the existing esptool 5.3.1 executable read the backup:

```powershell
& 'C:/Users/perie/AppData/Local/Arduino15/packages/esp32/tools/esptool_py/5.3.1/esptool.exe' --chip esp32 --port COM5 --baud 460800 --before no-reset --after no-reset --connect-attempts 2 read-flash 0 0x400000 node/evaluation/integration/node002-recovery/full-before.bin
python node/tests/recover_node002_inherited_resolution.py
& 'C:/Espressif/tools/python/v6.0.1/venv/Scripts/python.exe' node/tests/apply_node002_recovery.py --port COM5 --apply-verified-filesystem
```

These are incident-specific commands, not general provisioning instructions.
Preparation refuses an existing candidate directory. The apply helper checks
backup/candidate hashes and the physical MAC before writing. Do not rerun over
subsequent production events or on an unidentified board. The older checkpoint
bank and legacy NVS remain preserved for evidence; manual rollback or corruption
fallback can reintroduce inherited state and requires review.

Evidence in `integration/node002-recovery/`: `backup.log`, `full-before.bin`,
`firmware-identity.json`, `candidate-verification-v2.json`,
`quarantined-state-v2.json`, `replay-validation.json`, `apply.log`,
`device-verification.json`, `full-after-before-restart.bin`, `after-serial.log`,
`simultaneous-snapshots.json`, and `recovery-result.json`.

Backup SHA-256:
`5fcbc78cb39b13079a1cb4dc0f57ea644d6aae9219c9a32eca1d67e345c86fb1`.

This session verifies state recovery and simultaneous real telemetry. Controlled
sensor stimuli, targeted command routing, one-node communication isolation,
physical output behavior and NODE002 VIN-only operation remain separate checks.
The laptop and hotspot are shared points of failure. No general firmware
ownership-migration mechanism or new backend acceptance behavior was introduced.
