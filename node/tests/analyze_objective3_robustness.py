"""Describe the supplementary stress case; partial windows cannot pass the primary trial."""
import json
from collections import defaultdict
from pathlib import Path
from analyze_objective3 import slope

root=Path(__file__).resolve().parents[2]
out=root/'node/evaluation/objective3'
groups=defaultdict(list)
for line in (out/'robustness-wire.log').read_text().splitlines():
    scenario,topic,payload=line.split(' ',2)
    groups[scenario,topic.rsplit('/',1)[1]].append(json.loads(payload))
result=[]
for (scenario,mode),bodies in sorted(groups.items()):
    points=[];partial=0
    for b in bodies:
        if mode=='raw':points.append((b['at_ms']/3600000,b['temp']))
        else:
            points.append(((b['start_ms']+b['end_ms'])/7200000,b['t_avg']))
            partial+=b['n']!=(12 if mode=='agg60' else 60)
    estimate=slope(points)
    assert len(bodies)==dict(raw=700,agg60=60,agg300=12)[mode]
    assert (estimate>=1.5)==(scenario=='ramp')
    result.append(dict(scenario=scenario,mode=mode,messages=len(bodies),
                       missing_raw_samples=20,partial_windows=partial,slope_C_hour=estimate,
                       correct_slope_classification=True,primary_trial_complete=False))
(out/'robustness-analysis.json').write_text(json.dumps(result,indent=2))
print(json.dumps(result,indent=2))
