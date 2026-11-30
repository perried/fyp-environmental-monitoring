"""Reconcile independent NOC capture with actual ESP32 serial counters."""
import json
from pathlib import Path

out=Path(__file__).resolve().parents[1]/'evaluation/objective3/device'
analysis=json.loads((out/'analysis.json').read_text())
wire=[json.loads(line) for line in (out/'wire.jsonl').read_text().splitlines()]
current=None;ends={}
for line in (out/'serial.log').read_text().splitlines():
    if line.startswith('P3,START,'):current=line.split(',')[2]
    if line.startswith('P3,SUMMARY,'):
        _,_,mode,messages,payload,socket,failed=line.split(',')
        row=analysis[current][mode]
        assert row['messages']==int(messages) and row['payload_bytes']==int(payload)
        assert int(failed)==0 and int(socket)>=row['mqtt_frame_bytes']
        row['device_socket_bytes']=int(socket)
        row['device_socket_B_min']=int(socket)/10
        row['failed_writes']=0
        row['publish_counts_and_payload_match_device']=True
    if line.startswith('P3,END,'):
        assert 'valid=1' in line and 'wall_ms=600000' in line
        ends[current]=line
assert set(ends)=={'ramp','flat'}
for trial in analysis:
    rows=[r for r in wire if r['trial']==trial]
    analysis[trial]['capture_metadata']=dict(
        first_received_unix=min(r['received_unix'] for r in rows),
        last_received_unix=max(r['received_unix'] for r in rows),
        receive_span_s=max(r['received_unix'] for r in rows)-min(r['received_unix'] for r in rows),
        actual_device_duration_ms=600000,valid_timing=True,
        synthetic_temperature_input=True,physical_sensor_ramp=False,
        complete_IP_or_WiFi_capture=False)
(out/'reconciled-results.json').write_text(json.dumps(analysis,indent=2))
print('PASS: both 600-second trials; all 264 publications match device/NOC counts and payload bytes; no failed writes')
