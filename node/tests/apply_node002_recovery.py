"""Apply the verified NODE002 filesystem candidate, then verify ALL flash bytes.

Use the installed Espressif Python environment. Only the identified filesystem
partition is written. No backend receipt is forged and no database is changed.
The board must already be in download/stub mode; a mismatch leaves it there.
"""
import argparse
import hashlib
import json
from pathlib import Path
import esptool

p = argparse.ArgumentParser(description=__doc__)
p.add_argument('--port', required=True)
p.add_argument('--apply-verified-filesystem', action='store_true', required=True)
a = p.parse_args()
out = Path(__file__).resolve().parents[1] / 'evaluation/integration/node002-recovery'
info = json.loads((out / 'candidate-verification-v2.json').read_text())
backup = (out / 'full-before.bin').read_bytes()
candidate = (out / 'filesystem-candidate-v2.bin').read_bytes()
assert hashlib.sha256(backup).hexdigest() == info['backup_sha256']
assert hashlib.sha256(candidate).hexdigest() == info['candidate_sha256']
fs = info['filesystem']
assert fs['offset'] == 0x290000 and fs['size'] == len(candidate) == 0x160000
expected = backup[:fs['offset']] + candidate + backup[fs['offset'] + fs['size']:]
assert len(expected) == len(backup) == 0x400000
with esptool.detect_chip(a.port, baud=460800, connect_mode='no-reset', connect_attempts=2) as rom:
    mac = ':'.join(f'{b:02x}' for b in rom.read_mac())
    assert mac == 'b0:cb:d8:c9:cd:14', f'Wrong board: {mac}'
    esp = esptool.run_stub(rom)
    esp.change_baud(460800)
    esptool.write_flash(esp, [(fs['offset'], candidate)], compress=True)
    readback = esptool.read_flash(esp, 0, len(expected))
    (out / 'full-after-before-restart.bin').write_bytes(readback)
    if readback != expected:
        raise RuntimeError('Full flash mismatch; leave board in download mode for recovery')
    report = dict(device_mac=mac, device_written=True, filesystem_verified=True,
                  all_4194304_bytes_match_expected=True,
                  firmware_nvs_bootloader_and_other_partitions_unchanged=True,
                  readback_sha256=hashlib.sha256(readback).hexdigest(),
                  quarantined_ids=info['quarantined_ids'],
                  quarantined_episode_references=info['quarantined_episode_references'],
                  preserved_pending_count=info['queue_after'],
                  verification_before_application_restart=True)
    (out / 'device-verification.json').write_text(json.dumps(report, indent=2))
    print('NODE002_FULL_FLASH_VERIFIED; restarting original firmware', flush=True)
    esp.hard_reset()
