"""Read-only startup observation after a verified recovery-firmware upload."""
import argparse
import json
from pathlib import Path
import time
import urllib.request
import serial

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument('--node', type=int, choices=[1, 2], required=True)
parser.add_argument('--port', required=True)
parser.add_argument('--seconds', type=int, default=75)
parser.add_argument('--output', type=Path, help='Separate evidence directory for a later firmware revision')
args = parser.parse_args()
node_id = f'NODE{args.node:03d}'
out = args.output or Path(__file__).resolve().parents[1] / f'evaluation/temperature-recovery-20261122/{node_id.lower()}'
link = serial.Serial(port=None, baudrate=115200, timeout=.25)
link.dtr = link.rts = False
link.port = args.port
link.open()
started = time.monotonic()
next_snapshot = 0
samples = []
try:
    with (out / 'startup-serial.log').open('wb') as log:
        while time.monotonic() - started < args.seconds:
            data = link.read(4096)
            if data:
                log.write(data)
                log.flush()
            elapsed = time.monotonic() - started
            if elapsed < next_snapshot:
                continue
            with urllib.request.urlopen('http://127.0.0.1:8765/api/snapshot', timeout=5) as response:
                snapshot = json.load(response)
            sample = dict(elapsed_seconds=round(elapsed, 2), server_time=snapshot['server_time'],
                          nodes=snapshot['node'], settings=snapshot['site_settings'],
                          actuator_control=[c for c in snapshot.get('actuator_control',[]) if c['node_id']==node_id],
                          smoke_reset=[r for r in snapshot.get('smoke_reset',[]) if r['node_id']==node_id],
                          temperature_state=[t for t in snapshot.get('temperature_state', []) if t['node_id'] == node_id],
                          active_alerts=[a for a in snapshot['alert'] if a['node_id'] == node_id and a['status'] != 'RESOLVED'])
            samples.append(sample)
            print(json.dumps(dict(node_id=node_id, elapsed_seconds=sample['elapsed_seconds'],
                                  temperature_state=sample['temperature_state'])), flush=True)
            next_snapshot = elapsed + 10
finally:
    link.close()
    (out / 'observations.json').write_text(json.dumps(samples, indent=2))
print('OBSERVATION_COMPLETE', flush=True)
