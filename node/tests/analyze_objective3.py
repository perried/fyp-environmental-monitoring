"""Strict NOC-side Objective 3 JSON capture validation; counts are insufficient alone."""
import argparse
import json
import math
from pathlib import Path
from statistics import mean

BASE='fyp/objective3/NODE001_P3_BENCH/'


def slope(points):
    xs,ys=zip(*points)
    mx,my=mean(xs),mean(ys)
    return sum((x-mx)*(y-my) for x,y in points)/sum((x-mx)**2 for x in xs)


def mqtt_bytes(topic,body):
    remaining=2+len(topic.encode())+len(body.encode())
    size=remaining+1
    while True:
        size+=1;remaining//=128
        if not remaining:return size


def analyze(records,seconds,reference):
    result={}
    raw_samples={}
    for mode,window in [('raw',5),('agg60',60),('agg300',300)]:
        items=[r for r in records if r['topic']==BASE+mode]
        expected=list(range(0,seconds*1000,window*1000))
        keys=[];points=[]
        for item in items:
            body=json.loads(item['payload'])
            assert body['mode']==mode and body['node']=='NODE001_P3_BENCH'
            start=body['at_ms'] if mode=='raw' else body['start_ms']
            keys.append(start)
            if mode=='raw':
                values=[body['temp'],body['humidity']]
                at=start/3600000;value=body['temp']
                raw_samples[start]=(body['temp'],body['humidity'])
            else:
                assert body['end_ms']==start+window*1000 and body['n']==window//5
                assert body['t_min']<=body['t_avg']<=body['t_max']
                assert body['h_min']<=body['h_avg']<=body['h_max']
                values=[body[k] for k in ['t_min','t_max','t_avg','h_min','h_max','h_avg']]
                at=(start+body['end_ms'])/7200000;value=body['t_avg']
                samples=[raw_samples[t] for t in range(start,body['end_ms'],5000)]
                temperatures,humidities=zip(*samples)
                expected_values=[min(temperatures),max(temperatures),mean(temperatures),
                                 min(humidities),max(humidities),mean(humidities)]
                # Both raw and aggregate JSON round to .001; compare within the
                # combined rounding error, independently of the C++ accumulator.
                assert all(abs(a-b)<=.0011 for a,b in zip(values,expected_values)), 'Aggregate differs from its raw input window'
            assert all(isinstance(v,(int,float)) and math.isfinite(v) for v in values)
            points.append((at,value))
        assert sorted(keys)==expected, f'{mode}: missing, duplicate, or misaligned windows'
        estimate=slope(points)
        payload=sum(len(r['payload'].encode()) for r in items)
        frames=sum(mqtt_bytes(r['topic'],r['payload']) for r in items)
        result[mode]=dict(messages=len(items),payload_bytes=payload,mqtt_frame_bytes=frames,
             payload_B_min=payload/(seconds/60),mqtt_frame_B_min=frames/(seconds/60),
             slope_C_hour=estimate,correct_classification=(estimate>=1.5)==(reference>=1.5),
             slope_absolute_error=abs(estimate-reference),complete=True)
    return result


if __name__=='__main__':
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument('capture');ap.add_argument('--seconds',type=int,default=600)
    ap.add_argument('--output');args=ap.parse_args()
    records=[json.loads(line) for line in Path(args.capture).read_text().splitlines()]
    results={trial:analyze([r for r in records if r['trial']==trial],args.seconds,ref)
             for trial,ref in [('ramp',2),('flat',0)]}
    assert all(r['correct_classification'] for v in results.values() for r in v.values())
    encoded=json.dumps(results,indent=2)
    if args.output:Path(args.output).write_text(encoded)
    print(encoded)
