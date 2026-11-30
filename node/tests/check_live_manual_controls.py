"""Brief operational ON/OFF/AUTO check; does not generate or clear alerts."""
import datetime
import json
from pathlib import Path
import time
import urllib.request

BASE = 'http://127.0.0.1:8765'
OUT = Path(__file__).resolve().parents[1] / 'evaluation/manual-smoke-20261122/live-control-check.json'
targets = [(n, a) for n in ('NODE001', 'NODE002') for a in ('fan', 'buzzer')]
evidence = []

def snapshot():
    with urllib.request.urlopen(BASE + '/api/snapshot', timeout=5) as response:
        return json.load(response)

def command(node, actuator, mode):
    request = urllib.request.Request(BASE + f'/api/nodes/{node}/actuators/{actuator}',
        data=json.dumps({'mode': mode}).encode(), headers={'Content-Type': 'application/json'}, method='POST')
    with urllib.request.urlopen(request, timeout=5) as response:
        return json.load(response)

try:
    for mode in ('ON', 'OFF', 'AUTO'):
        desired = {(n, a): command(n, a, mode) for n, a in targets}
        if mode != 'AUTO':
            for row in desired.values():
                start = datetime.datetime.fromisoformat(row['requested_at']).timestamp()
                assert 299 <= row['expires_at'] - start <= 300
        deadline = time.monotonic() + 35
        while True:
            rows = {(r['node_id'], r['actuator']): r for r in snapshot()['actuator_control']}
            if all(rows[k]['applied_revision'] == v['revision'] and
                   rows[k]['effective_mode'] == mode and not rows[k]['last_error'] and
                   bool(rows[k]['output_on']) == (mode == 'ON') for k, v in desired.items()):
                evidence.append({'mode': mode, 'reports': [rows[k] for k in targets]})
                print(mode, 'confirmed by both nodes for fan and buzzer', flush=True)
                break
            assert time.monotonic() < deadline, f'Timed out waiting for {mode}'
            time.sleep(1)
finally:
    # Always leave automatic control requested, even if verification fails.
    for n, a in targets:
        command(n, a, 'AUTO')
    OUT.write_text(json.dumps(evidence, indent=2))
