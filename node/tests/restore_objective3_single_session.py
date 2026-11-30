"""Restore and read back NODE001 in ONE esptool session before application restart.

Run with the already installed Espressif Python environment, which has esptool.
This avoids closing/reopening CH340 between the write and verification read.
"""
import argparse
import hashlib
import json
from pathlib import Path
import esptool

parser=argparse.ArgumentParser(description=__doc__)
parser.add_argument('--port',required=True)
parser.add_argument('--before',choices=['default-reset','no-reset'],default='no-reset')
parser.add_argument('--connect-baud',type=int,default=115200)
parser.add_argument('--nvs-only',action='store_true',help='Restore verified NVS after an app-identical readback')
parser.add_argument('--verify-only',action='store_true',help='Read/compare only; never write flash')
parser.add_argument('--read-baud',type=int,default=460800)
parser.add_argument('--nvs-was-restored',action='store_true',help='Record the already completed NVS restoration')
args=parser.parse_args()
nvs_restored=args.nvs_only or args.nvs_was_restored
out=Path(__file__).resolve().parents[1]/'evaluation/objective3/device'
info=json.loads((out/'backup-verification.json').read_text())
backup=(out/'node001-full-before.bin').read_bytes()
app=(out/'restore-app.bin').read_bytes()
assert hashlib.sha256(backup).hexdigest()==info['backup_sha256']
assert hashlib.sha256(app).hexdigest()==info['restore_sha256']
assert app==backup[info['app']['offset']:info['app']['offset']+info['app']['size']]
if args.nvs_only:
    current=(out/'node001-full-restored.bin').read_bytes()
    nvs=next(p for p in info['partitions'] if p['label']=='nvs')
    start=nvs['offset'];end=start+nvs['size']
    assert current[:start]==backup[:start] and current[end:]==backup[end:]
    address_data=[(start,backup[start:end])]
else:
    address_data=[(info['app']['offset'],app)]
with esptool.detect_chip(args.port,baud=args.connect_baud,connect_mode=args.before,connect_attempts=2) as rom:
    esp=esptool.run_stub(rom)
    esp.change_baud(args.read_baud)
    if not args.verify_only:esptool.write_flash(esp,address_data,compress=True)
    readback=esptool.read_flash(esp,0,len(backup))
    (out/'node001-full-restored.bin').write_bytes(readback)
    if readback!=backup and not args.nvs_only and not args.verify_only:
        nvs=next(p for p in info['partitions'] if p['label']=='nvs')
        start=nvs['offset'];end=start+nvs['size']
        if readback[:start]==backup[:start] and readback[end:]==backup[end:]:
            # SDK PHY calibration can persist despite WiFi.persistent(false).
            # Restore only the independently identified differing partition.
            (out/'node001-after-app-restore-before-nvs.bin').write_bytes(readback)
            esptool.write_flash(esp,[(start,backup[start:end])],compress=True)
            nvs_restored=True
            readback=esptool.read_flash(esp,0,len(backup))
            (out/'node001-full-restored.bin').write_bytes(readback)
    if readback!=backup:
        raise RuntimeError('Full flash readback differs: retain evidence and inspect before declaring restoration')
    (out/'full-flash-restoration.json').write_text(json.dumps(dict(
        full_flash_byte_identical=True,bytes_verified=len(readback),
        sha256=hashlib.sha256(readback).hexdigest(),
        esptool_version=esptool.__version__,verification_before_application_restart=True,
        nvs_restored_from_backup=nvs_restored),indent=2))
    print('FULL_FLASH_BYTE_IDENTICAL_BEFORE_RESTART',flush=True)
    esp.hard_reset()
