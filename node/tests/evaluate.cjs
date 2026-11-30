// Repeatable labelled replay. Both algorithms consume identical samples/timestamps.
const fs=require('node:fs'),path=require('node:path');
const args=process.argv.slice(2),arg=(name,fallback)=>args.includes(name)?args[args.indexOf(name)+1]:fallback;
const threshold=Number(arg('--threshold',27));
const margin=Number(arg('--margin',1));
if(!Number.isFinite(margin)||margin<=0||margin>10)throw Error('Invalid --margin');
if(!Number.isFinite(threshold)||threshold < -40||threshold>80)throw Error('Invalid --threshold');
let seed=417;
function random(){seed=(1664525*seed+1013904223)>>>0;return seed/4294967296;}
function fixtures(){
  const rows=[];
  for(const family of ['normal','spike','oscillation','sustained','noise_invalid','gradual'])for(let trial=0;trial<20;trial++){
    for(let t=0;t<=150;t+=2){
      let truth=threshold-3,value=truth+(random()-.5)*.6,hazard=false;
      if(family==='spike'&&t===40+trial%5*4)value=threshold+8;
      if(family==='oscillation'&&t>=30&&t<110)value=threshold+(t%4===0?.4:-.4);
      if(family==='noise_invalid'){
        value=truth+(random()-.5)*2;
        if(t===30||t===70)value=NaN;
        if(t===50||t===100)value=threshold+5;
      }
      if(family==='sustained'&&t>=40&&t<110){hazard=true;value=threshold+4+(random()-.5)*.6;}
      if(family==='gradual'){
        truth=t<30?threshold-3:t<110?threshold-3+(t-30)*.15:threshold-3;
        hazard=truth>threshold;value=truth+(random()-.5)*.1;
      }
      rows.push({scenario:`${family}-${trial}`,family,time_s:t,temperature_c:value,hazard:hazard?1:0});
    }
  }
  return rows;
}
function readCSV(file){
  const lines=fs.readFileSync(file,'utf8').trim().split(/\r?\n/),headers=lines.shift().split(',');
  for(const field of ['scenario','time_s','temperature_c','hazard'])if(!headers.includes(field))throw Error(`Missing ${field}`);
  return lines.map(line=>{
    const r=Object.fromEntries(line.split(',').map((v,i)=>[headers[i],v]));
    if(!/^[a-zA-Z0-9_-]+$/.test(r.scenario)||!['0','1'].includes(r.hazard))throw Error('Invalid scenario/ground truth');
    const t=Number(r.time_s);if(!Number.isFinite(t)||t<0||t*1000>0xffffffff)throw Error('Invalid time_s');
    const v=r.temperature_c.trim()===''?NaN:Number(r.temperature_c);
    return {scenario:r.scenario,family:r.family||'recorded',time_s:t,temperature_c:v,hazard:Number(r.hazard)};
  });
}
function score(rows,key){
  let falseAlarms=0,activations=0,switches=0,negativeWindows=0,falseWindows=0,events=0,missed=0;
  const latencies=[];
  let prev=false,windowFP=false,prevHazard=null,eventStart=null,detected=false;
  function close(){
    if(prevHazard===false){negativeWindows++;if(windowFP)falseWindows++;}
    if(prevHazard===true&&!detected)missed++;
  }
  for(const r of rows){
    const h=!!r.hazard,on=!!r[key];
    if(h!==prevHazard){close();windowFP=false;prevHazard=h;if(h){events++;eventStart=r.time_s;detected=false;}}
    if(on!==prev){switches++;if(on){activations++;if(!h){falseAlarms++;windowFP=true;}}}
    if(h&&on&&!detected){latencies.push(r.time_s-eventStart);detected=true;}
    prev=on;
  }
  close();
  return {false_alarms:falseAlarms,activations,negative_windows:negativeWindows,false_alarm_windows:falseWindows,
    false_alarm_rate_percent:negativeWindows?100*falseWindows/negativeWindows:null,
    false_discovery_percent:activations?100*falseAlarms/activations:0,
    genuine_events:events,detected:events-missed,missed,latency_seconds:latencies,
    max_latency_seconds:latencies.length?Math.max(...latencies):null,
    switches,duration_seconds:Math.max(2,rows.at(-1).time_s-rows[0].time_s+2),switches_per_hour:switches/(Math.max(2,rows.at(-1).time_s-rows[0].time_s+2)/3600)};
}
(async()=>{
  const a=await require('./build_runner.cjs')(),input=arg('--csv',null),rows=input?readCSV(input):fixtures();
  const groups=Map.groupBy(rows,r=>r.scenario),results=[],trace=[];
  for(const [scenario,sequence] of groups){
    a.reset();let baseline=false,last=-1;
    for(const r of sequence){
      if(r.time_s<=last)throw Error(`${scenario}: timestamps must increase`);last=r.time_s;
      const valid=Number.isFinite(r.temperature_c)&&r.temperature_c>=-40&&r.temperature_c<=80;
      // Threshold baseline retains its state on invalid reads; missing data is never zero.
      if(valid)baseline=r.temperature_c>threshold;
      a.sample(r.temperature_c,r.time_s*1000,threshold,margin,10000,10000);
      Object.assign(r,{baseline:baseline?1:0,proposed:a.active(),filtered_c:a.median(),fault:a.fault(),pending:a.pending(),fan:a.fan()});
      trace.push(r);
    }
    results.push({scenario,family:sequence[0].family,baseline:score(sequence,'baseline'),proposed:score(sequence,'proposed')});
  }
  function total(key){
    const rows=results.map(r=>r[key]),out={};
    for(const field of ['false_alarms','activations','negative_windows','false_alarm_windows','genuine_events','detected','missed','switches'])out[field]=rows.reduce((s,r)=>s+r[field],0);
    out.false_alarm_rate_percent=out.negative_windows?100*out.false_alarm_windows/out.negative_windows:null;
    out.false_discovery_percent=out.activations?100*out.false_alarms/out.activations:0;
    out.latency_seconds=rows.flatMap(r=>r.latency_seconds);
    out.max_latency_seconds=out.latency_seconds.length?Math.max(...out.latency_seconds):null;
    out.mean_latency_seconds=out.latency_seconds.length?out.latency_seconds.reduce((s,n)=>s+n,0)/out.latency_seconds.length:null;
    out.duration_seconds=rows.reduce((s,r)=>s+r.duration_seconds,0);
    out.switches_per_hour=out.switches/(out.duration_seconds/3600);
    out.accepted=out.false_alarm_rate_percent!==null&&out.false_alarm_rate_percent<5&&out.genuine_events>0&&out.missed===0&&out.max_latency_seconds<=30;
    return out;
  }
  const report={source:input||'Deterministic synthetic fixtures (seed 417), NOT physical evidence',threshold_c:threshold,hysteresis_margin_c:margin,
    definitions:{false_alarm_rate:'100 * negative ground-truth windows containing >=1 false activation / all negative ground-truth windows. A window is a contiguous hazard=0 interval within a scenario.',
      false_alarms:'Alarm rising edges outside hazard=1 windows; recovery tails are not new activations.',
      false_discovery:'100 * false rising edges / all rising edges.',
      latency:'Seconds from labelled genuine-event onset to first active alarm within the event; already active at onset has latency 0. Misses counted separately.',
      switches:'All rising and falling edges; aggregate frequency divides by observed duration, assuming a final 2-second sampling interval.'},
    baseline:total('baseline'),proposed:total('proposed'),scenarios:results};
  const out=path.resolve(arg('--out',path.join(__dirname,`../evaluation/objective4-margin-${margin}c`)));fs.mkdirSync(out,{recursive:true});
  fs.writeFileSync(path.join(out,'results.json'),JSON.stringify(report,null,2));
  const cols=['scenario','family','time_s','temperature_c','hazard','baseline','proposed','filtered_c','fault','pending','fan'];
  fs.writeFileSync(path.join(out,'samples.csv'),cols.join(',')+'\n'+trace.map(r=>cols.map(c=>typeof r[c]==='number'&&!Number.isFinite(r[c])?'':r[c]).join(',')).join('\n')+'\n');
  const fields=['negative_windows','false_alarm_windows','false_discovery_percent','false_alarms','false_alarm_rate_percent','genuine_events','detected','missed','max_latency_seconds','mean_latency_seconds','switches','switches_per_hour','accepted'];
  const md=`# Objective 4 replay results\n\n${report.source}\n\nThreshold: ${threshold} °C. Median 5; confirmation 10 s; margin ${margin} °C; recovery 10 s.\n\n| Metric | Baseline | Proposed |\n|---|---:|---:|\n`+fields.map(f=>`| ${f} | ${report.baseline[f]} | ${report.proposed[f]} |`).join('\n')+'\n\n'+Object.entries(report.definitions).map(([k,v])=>`- ${k}: ${v}`).join('\n')+'\n\nSynthetic results demonstrate these scenarios only; physical performance and population false-alarm rate remain unverified.\n';
  fs.writeFileSync(path.join(out,'Report.md'),md);console.log(md);
})().catch(e=>{console.error(e);process.exitCode=1;});
