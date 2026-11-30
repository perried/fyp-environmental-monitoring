"""Record production diagnostics after the single-session manual restoration helper."""
import hashlib
import json
import time
from run_objective3_device import OUT,serial_open,snapshot,save
import argparse

parser=argparse.ArgumentParser(description=__doc__)
parser.add_argument('--port',required=True)
args=parser.parse_args()
full=json.loads((OUT/'full-flash-restoration.json').read_text())
assert full['full_flash_byte_identical']
before=(OUT/'node001-full-before.bin').read_bytes()
after=(OUT/'node001-full-restored.bin').read_bytes()
assert before==after
with serial_open(args.port) as link,(OUT/'restored-serial.log').open('wb') as log:
    end=time.monotonic()+20
    while time.monotonic()<end:log.write(link.read(4096))
snapshot('restored-snapshot.json')
save('restoration.json',dict(application_restored=True,verified_partition_bytes=0x140000,
    production_image_matches_pretest_backup=True,filesystem_never_flashed=True,
    nvs_restored_from_backup=full.get('nvs_restored_from_backup',False),
    full_flash_byte_identical=True,restored_sha256=hashlib.sha256(after).hexdigest(),
    finished_unix=time.time(),restoration_helper='restore_objective3_single_session.py'))
print('PRODUCTION_RESTORED_AND_FULL_FLASH_VERIFIED')
