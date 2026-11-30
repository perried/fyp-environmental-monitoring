"""Validate every serialized seeded trial and compare synthetic decision availability."""
import json
from collections import defaultdict
from pathlib import Path
from statistics import mean
from analyze_objective3 import analyze,slope

root=Path(__file__).resolve().parents[2]
out=root/'node/evaluation/objective3'
groups=defaultdict(list)
for line in (out/'extended-wire.log').read_text().splitlines():
    scenario,trial,topic,payload=line.split(' ',3)
    groups[scenario,int(trial)].append(dict(topic=topic,payload=payload))
summary={mode:dict(tp=0,tn=0,fp=0,fn=0,errors=[],ramp_delay_s=[],flat_early_positives=0)
         for mode in ['raw','agg60','agg300']}
rows=[]
for (scenario,trial),records in sorted(groups.items()):
    reference=2 if scenario=='ramp' else 0
    result=analyze(records,3600,reference)
    for mode,data in result.items():
        detected=data['slope_C_hour']>=1.5
        target=summary[mode]
        target['tp' if detected and reference else 'fp' if detected else 'fn' if reference else 'tn']+=1
        target['errors'].append(data['slope_absolute_error'])
        points=[];consecutive=0;delay=None
        sx=sy=sxx=sxy=0.0
        for item in [r for r in records if r['topic'].endswith('/'+mode)]:
            body=json.loads(item['payload'])
            ready=body['at_ms'] if mode=='raw' else body['end_ms']
            at=ready if mode=='raw' else (body['start_ms']+body['end_ms'])/2
            value=body['temp'] if mode=='raw' else body['t_avg']
            points.append((at/3600000,value))
            x=at/3600000
            sx+=x;sy+=value;sxx+=x*x;sxy+=x*value
            if ready<900000 or len(points)<3:continue
            n=len(points)
            estimate_so_far=(n*sxy-sx*sy)/(n*sxx-sx*sx)
            positive=estimate_so_far>=1.5
            consecutive=consecutive+1 if positive else 0
            if consecutive>=2:
                delay=ready/1000
                break
        if reference and delay is not None:target['ramp_delay_s'].append(delay)
        if not reference and delay is not None:target['flat_early_positives']+=1
        rows.append(dict(scenario=scenario,trial=trial,mode=mode,**data,synthetic_early_decision_s=delay))
for mode,target in summary.items():
    assert target['tp']+target['fn']==100 and target['tn']+target['fp']==100
    target['sensitivity']=target['tp']/100
    target['specificity']=target['tn']/100
    target['balanced_accuracy']=(target['sensitivity']+target['specificity'])/2
    target['slope_error_max']=max(target.pop('errors'))
    delays=target.pop('ramp_delay_s')
    target['synthetic_ramp_decisions']=len(delays)
    target['synthetic_early_decision_s_range']=[min(delays),max(delays)] if delays else None
    one=next(r for r in rows if r['mode']==mode)
    target['payload_B_min']=one['payload_B_min'];target['mqtt_frame_B_min']=one['mqtt_frame_B_min']
    assert target['sensitivity']>=.95 and target['specificity']>=.95
(out/'extended-analysis.json').write_text(json.dumps(dict(protocol=dict(
    seconds=3600,positive_trials=100,flat_trials=100,noise_uniform_C=.12,
    seed='1234567 + trial * 97; paired ramp/flat seeds',classification_slope_C_hour=1.5,
    early_min_elapsed_s=900,early_min_points=3,early_consecutive_positives=2,
    timestamps='raw sample time; aggregate midpoint; early availability at exclusive window end',
    inference='deterministic synthetic model only; not physical reliability'),summary=summary,rows=rows),indent=2))
print(json.dumps(summary,indent=2))
