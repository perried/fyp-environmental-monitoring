"""Build a node-specific application and capture the exact source hashes used."""
import argparse
import hashlib
import json
from pathlib import Path
import shutil
import subprocess

ROOT=Path(__file__).resolve().parents[2]
parser=argparse.ArgumentParser(description=__doc__)
parser.add_argument('--node',type=int,choices=[1,2],required=True)
args=parser.parse_args()
sketch=ROOT/'node/EnvironmentalMonitor'
def hashes():
    return {p.name:hashlib.sha256(p.read_bytes()).hexdigest() for p in sorted(sketch.iterdir())
            if p.suffix in ('.h','.cpp','.ino') and p.name!='Secrets.h'}
before=hashes()
cli='C:/Users/perie/AppData/Local/Programs/Arduino IDE/resources/app/lib/backend/resources/arduino-cli.exe'
cache=ROOT/f'node/build-recovery-node{args.node}'
subprocess.run([cli,'compile','--config-file',str(ROOT/'node/arduino-objective4.yaml'),
                '--fqbn','esp32:esp32:esp32','--build-path',str(cache),
                '--build-property',f'build.extra_flags=-DCEMS_NODE_NUMBER={args.node}',str(sketch)],check=True,
               creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
assert hashes()==before,'Firmware source changed during the build; rebuild before deploying'
output=ROOT/f'node/build-manual-smoke-node{args.node}'
output.mkdir(exist_ok=True)
for path in list(cache.glob('*.bin'))+[cache/'build.options.json']:shutil.copy2(path,output/path.name)
(output/'source-hashes.json').write_text(json.dumps(before,indent=2))
print(f'FINAL_SOURCE_VERIFIED_NODE{args.node:03d}',flush=True)
