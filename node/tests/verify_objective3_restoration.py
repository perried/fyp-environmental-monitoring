"""Separate production-function gate after the full flash has been restored."""
from datetime import datetime
import json
from pathlib import Path
import sqlite3
import time
import urllib.request

root=Path(__file__).resolve().parents[2]
out=root/'node/evaluation/objective3/device'
restore=json.loads((out/'restoration.json').read_text())
assert restore['full_flash_byte_identical']
serial=(out/'restored-serial.log').read_bytes().decode(errors='replace')
assert 'queue=0 available=1' in serial, 'Production queue not confirmed empty and available'
assert 'Wi-Fi=UP UTC=READY broker=UP' in serial, 'Production connectivity/time not confirmed'
snapshots=[]
for i in range(3):
    with urllib.request.urlopen('http://127.0.0.1:8765/api/snapshot',timeout=10) as response:
        snapshot=json.load(response)
    now=datetime.fromisoformat(snapshot['server_time'].replace('Z','+00:00'))
    readings=[r for r in snapshot['latest'] if r['sensor_id'] in ['N1_TEMP01','N1_HUM01','N1_SMK01']]
    assert len(readings)==3
    aged=[]
    for row in readings:
        age=(now-datetime.fromisoformat(row['received_at'].replace('Z','+00:00'))).total_seconds()
        assert 0<=age<=12, f'Stale production reading: {row["sensor_id"]}, {age}'
        aged.append(dict(row,age_seconds=age))
    snapshots.append(dict(server_time=snapshot['server_time'],readings=aged))
    if i<2:time.sleep(5)
first={r['sensor_id']:r['received_at'] for r in snapshots[0]['readings']}
assert all(r['received_at']>first[r['sensor_id']] for r in snapshots[-1]['readings'])
with sqlite3.connect(root/'backend/data/cems.sqlite3') as db:
    # This experiment uses a different namespace and never calls the production store.
    contaminated=db.execute("SELECT count(*) FROM message_delivery WHERE node_id='NODE001_P3_BENCH'").fetchone()[0]
assert contaminated==0
result=dict(full_flash_byte_identical=True,queue_empty_and_available=True,
    wifi_utc_broker_ready=True,three_checks_over_seconds=10,
    production_readings_advance=True,experiment_deliveries_in_production=contaminated,
    checks=snapshots)
(out/'production-function-verification.json').write_text(json.dumps(result,indent=2))
print(json.dumps({k:v for k,v in result.items() if k!='checks'},indent=2))
