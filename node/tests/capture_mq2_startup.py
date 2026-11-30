"""Capture a real startup; reset the explicitly selected USB board via RTS.

Run after application upload with esptool --after no-reset. No smoke stimulus
is generated. Inspect the log and snapshots separately from host test results.
"""
import argparse
import json
from pathlib import Path
import time
import urllib.request

import serial

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument('--port', required=True)
parser.add_argument('--node', required=True, choices=['NODE001', 'NODE002'])
parser.add_argument('--seconds', type=float, default=320)
parser.add_argument('--output', type=Path, help='Separate evidence directory for another warm-up trial')
args = parser.parse_args()
out = args.output or Path(__file__).resolve().parents[1] / 'evaluation' / 'mq2-warmup'
out.mkdir(exist_ok=True, parents=True)
prefix = args.node.lower()
link = serial.Serial(port=None, baudrate=115200, timeout=.2)
link.dtr = False
link.rts = False
link.port = args.port
with link, (out / f'{prefix}-startup.log').open('wb') as log:
    link.rts = True
    time.sleep(.15)
    link.rts = False
    started = time.monotonic()
    next_snapshot = 20
    while time.monotonic() - started < args.seconds:
        log.write(link.read(8192))
        log.flush()
        elapsed = time.monotonic() - started
        if elapsed >= next_snapshot:
            try:
                with urllib.request.urlopen('http://127.0.0.1:8765/api/snapshot', timeout=3) as response:
                    data = json.load(response)
                (out / f'{prefix}-dashboard-{next_snapshot:03d}s.json').write_text(
                    json.dumps(data, indent=2), encoding='utf-8')
                print(f'{args.node}: captured Serial and dashboard at {elapsed:.0f}s', flush=True)
            except Exception as exc:
                print(f'Dashboard capture failed: {exc}', flush=True)
            next_snapshot += 60
print(f'{args.node}: capture complete ({args.seconds:.0f}s); {out}', flush=True)
