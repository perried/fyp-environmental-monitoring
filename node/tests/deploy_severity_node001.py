"""Application-only NODE001 update and full readback in one serial session.

Requires the existing pre-update backup and manually selected ROM download mode.
Uses the installed Espressif Python environment; does not format any partition.
"""
import argparse
import hashlib
import json
from pathlib import Path
import esptool

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / 'node/evaluation/severity-20261122/node001-deployment'
parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument('--port', required=True)
parser.add_argument('--connect-baud', type=int, default=115200)
args = parser.parse_args()
info = json.loads((OUT / 'pre-update-verification.json').read_text())
backup = (OUT / 'pre-update-full-flash.bin').read_bytes()
image = (ROOT / 'node/build-severity-node1/EnvironmentalMonitor.ino.bin').read_bytes()
assert args.port == info['port']
assert hashlib.sha256(backup).hexdigest() == info['backup_sha256']
assert hashlib.sha256(image).hexdigest() == info['image_sha256']
assert info['partition_table_matches']
start, end = info['application_offset'], info['erase_end']
expected = backup[:start] + image + b'\xff' * (end - start - len(image)) + backup[end:]

with esptool.detect_chip(args.port, baud=args.connect_baud, connect_mode='no-reset', connect_attempts=2) as rom:
    mac = ':'.join(f'{v:02x}' for v in rom.read_mac())
    assert mac == info['mac'], 'Connected ESP32 identity differs from the backup'
    esp = esptool.run_stub(rom)
    esp.change_baud(460800)
    esptool.write_flash(esp, [(start, image)], compress=True)
    readback = esptool.read_flash(esp, 0, len(backup))
    (OUT / 'post-update-full-flash.bin').write_bytes(readback)
    result = dict(node_id='NODE001', port=args.port, mac=mac,
                  application_matches=readback[start:start+len(image)] == image,
                  outside_application_erase_range_unchanged=(readback[:start] == backup[:start]
                                                           and readback[end:] == backup[end:]),
                  full_flash_matches_expected=readback == expected,
                  before_sha256=info['backup_sha256'],
                  after_sha256=hashlib.sha256(readback).hexdigest(),
                  bytes_verified=len(readback), esptool_version=esptool.__version__)
    (OUT / 'deployment-verification.json').write_text(json.dumps(result, indent=2))
    assert all(result[k] for k in ('application_matches', 'outside_application_erase_range_unchanged',
                                  'full_flash_matches_expected')), 'Flash mismatch; inspect backup before reset'
    print('APPLICATION_AND_PRESERVED_PARTITIONS_VERIFIED', flush=True)
    esp.hard_reset()
