const {test}=require('node:test'),assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path'),os=require('node:os'),{execFileSync}=require('node:child_process');
test('replay counts missed hazards, false windows and rejects malformed ground truth',()=>{
  const dir=fs.mkdtempSync(path.join(os.tmpdir(),'objective4-'));
  try {
    const csv=path.join(dir,'input.csv'),out=path.join(dir,'out');
    const rows=['scenario,time_s,temperature_c,hazard'];
    for(let t=0;t<=80;t+=2)rows.push(`fault,${t},${t>=20?'':24},${t>=20&&t<=60?1:0}`);
    for(let t=0;t<=80;t+=2)rows.push(`spike,${t},${t===20?40:24},0`);
    fs.writeFileSync(csv,rows.join('\n'));
    const run=()=>execFileSync(process.execPath,[path.join(__dirname,'evaluate.cjs'),'--csv',csv,'--out',out],{stdio:'pipe'});
    run();const r=JSON.parse(fs.readFileSync(path.join(out,'results.json')));
    assert.equal(r.proposed.genuine_events,1);assert.equal(r.proposed.missed,1);assert.equal(r.proposed.detected,0);
    assert.equal(r.proposed.max_latency_seconds,null);assert.equal(r.proposed.accepted,false);
    assert.equal(r.baseline.false_alarms,1);assert.equal(r.baseline.false_alarm_windows,1);
    assert.equal(r.baseline.negative_windows,3);assert.equal(r.proposed.false_alarms,0);
    fs.writeFileSync(csv,'scenario,time_s,temperature_c,hazard\nbad,0,24,maybe\n');
    assert.throws(run,/Invalid scenario\/ground truth/);
  } finally { fs.rmSync(dir,{recursive:true,force:true}); }
});
