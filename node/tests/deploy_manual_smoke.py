"""Deploy five-minute overrides and the latched smoke alarm with full backup and readback.

Run with the installed Espressif Python. Only the application is written.
Confirm the selected node by live serial observation before entering download mode.
"""
import argparse
import hashlib
import json
from pathlib import Path
import struct
import esptool

ROOT = Path(__file__).resolve().parents[2]

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument('--port', required=True)
parser.add_argument('--node', type=int, choices=[1,2], required=True)
parser.add_argument('--before', choices=['default-reset', 'no-reset'], default='no-reset')
parser.add_argument('--connect-baud', type=int, default=115200)
parser.add_argument('--reuse-backup', action='store_true', help='Reuse the saved backup after a pre-write guard stopped the first session')
args = parser.parse_args()
node_id=f'NODE{args.node:03d}'
OUT=ROOT/f'node/evaluation/manual-smoke-20261122/{node_id.lower()}'
BUILD=ROOT/f'node/build-manual-smoke-node{args.node}'
source_hashes=json.loads((BUILD/'source-hashes.json').read_text())
for name,digest in source_hashes.items():
    assert hashlib.sha256((ROOT/'node/EnvironmentalMonitor'/name).read_bytes()).hexdigest()==digest, 'Firmware changed after build; rebuild before upload'
assert f'Node: {node_id}' in (OUT / 'pre-update-serial.log').read_text()
options = json.loads((BUILD / 'build.options.json').read_text())
assert f'CEMS_NODE_NUMBER={args.node}' in options['customBuildProperties']
image = (BUILD / 'EnvironmentalMonitor.ino.bin').read_bytes()
table = (BUILD / 'EnvironmentalMonitor.ino.partitions.bin').read_bytes()
backup_path = OUT / 'pre-update-full-flash.bin'
assert args.reuse_backup == backup_path.exists(), 'Preserve the existing backup; explicitly choose reuse after inspecting it'
known = json.loads((ROOT/f'node/evaluation/severity-20261122/{node_id.lower()}-deployment/deployment-verification.json').read_text())

with esptool.detect_chip(args.port, baud=args.connect_baud, connect_mode=args.before, connect_attempts=2) as rom:
    mac = ':'.join(f'{v:02x}' for v in rom.read_mac())
    assert mac == known['mac'], 'Connected device does not match the selected node'
    esp = esptool.run_stub(rom)
    esp.change_baud(460800)
    if args.reuse_backup:
        backup = backup_path.read_bytes()
        # Never reuse another device's image or overwrite the original backup.
        current = esptool.read_flash(esp, 0, len(backup), no_progress=True)
        assert current == backup, 'Device state changed since backup'
    else:
        backup = esptool.read_flash(esp, 0, 0x400000, no_progress=True)
        backup_path.write_bytes(backup)
    assert len(backup) == 0x400000
    assert backup[0x8000:0x8000 + len(table)] == table, 'Partition table mismatch'
    partitions = []
    for i in range(0, 0xc00, 32):
        magic, kind, subtype, offset, size, label, flags = struct.unpack(
            '<HBBII16sI', backup[0x8000+i:0x8000+i+32])
        if magic == 0x50aa:
            partitions.append(dict(type=kind, subtype=subtype, offset=offset,
                                   size=size, label=label.split(b'\0')[0].decode()))
    app = next(p for p in partitions if p['type'] == 0 and p['offset'] == 0x10000)
    assert len(image) <= app['size']
    assert (node_id+'\0').encode() in backup[app['offset']:app['offset']+app['size']], 'Backed-up app does not match the selected node'
    ota = next(p for p in partitions if p['type'] == 1 and p['subtype'] == 0)
    boot_selection = (BUILD / 'boot_app0.bin').read_bytes()
    assert backup[ota['offset']:ota['offset']+len(boot_selection)] == boot_selection, 'Inspect non-default OTA boot selection before writing app0'
    start = app['offset']
    end = start + ((len(image) + 4095) // 4096) * 4096
    info = dict(node_id=node_id, port=args.port, mac=mac, partitions=partitions,
                partition_table_matches=True, backup_bytes=len(backup),
                backup_sha256=hashlib.sha256(backup).hexdigest(),
                image_bytes=len(image), image_sha256=hashlib.sha256(image).hexdigest(),
                application_offset=start, erase_end=end)
    (OUT / 'pre-update-verification.json').write_text(json.dumps(info, indent=2))
    print('FULL_BACKUP_SAVED_AND_PARTITIONS_VERIFIED', flush=True)
    esptool.write_flash(esp, [(start, image)], compress=True)
    readback = esptool.read_flash(esp, 0, len(backup), no_progress=True)
    (OUT / 'post-update-full-flash.bin').write_bytes(readback)
    expected = backup[:start] + image + b'\xff' * (end-start-len(image)) + backup[end:]
    result = dict(node_id=node_id, port=args.port, mac=mac,
                  application_matches=readback[start:start+len(image)] == image,
                  outside_application_erase_range_unchanged=(readback[:start] == backup[:start]
                                                           and readback[end:] == backup[end:]),
                  full_flash_matches_expected=readback == expected,
                  before_sha256=info['backup_sha256'],
                  after_sha256=hashlib.sha256(readback).hexdigest(),
                  bytes_verified=len(readback), esptool_version=esptool.__version__)
    (OUT / 'deployment-verification.json').write_text(json.dumps(result, indent=2))
    assert all(result[k] for k in ('application_matches', 'outside_application_erase_range_unchanged',
                                  'full_flash_matches_expected')), 'Flash mismatch; inspect before reset'
    print('APPLICATION_AND_PRESERVED_PARTITIONS_VERIFIED', flush=True)
    esp.hard_reset()
