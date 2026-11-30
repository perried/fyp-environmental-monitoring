const {test,before}=require('node:test'),assert=require('node:assert/strict');
let a;
before(async()=>{a=await require('./build_runner.cjs')();});
function sample(v,t,limit=27){a.sample(v,t>>>0,limit,1,10000,10000);}
function warm(v=24,start=0){a.reset();for(let t=0;t<=8000;t+=2000)sample(v,start+t);}
function heat(start=10000){for(let t=start;t<=start+14000;t+=2000)sample(30,t);}
test('rolling median rejects spike, replaces oldest, and computes startup median',()=>{
  a.reset();sample(10,0);sample(20,2000);assert.equal(a.median(),15);
  sample(50,4000);sample(30,6000);sample(40,8000);assert.equal(a.median(),30);
  sample(60,10000);assert.equal(a.median(),40);
});
test('five fresh samples and 10 seconds continuous high required; equality resets pending',()=>{
  warm();for(let t=10000;t<=22000;t+=2000)sample(30,t);
  assert.equal(a.pending(),1);assert.equal(a.active(),0);sample(30,24000);assert.equal(a.active(),1);
  warm();for(let t=10000;t<=16000;t+=2000)sample(30,t);
  for(let t=18000;t<=22000;t+=2000)sample(27,t);
  assert.equal(a.pending(),0);assert.equal(a.active(),0);
});
test('hysteresis holds high alarm in band; recovery requires 10 seconds at <=26 C',()=>{
  warm();heat();for(let t=26000;t<=46000;t+=2000)sample(26.5,t);assert.equal(a.active(),1);
  for(let t=48000;t<=60000;t+=2000)sample(26,t);assert.equal(a.active(),1);
  sample(26,62000);assert.equal(a.active(),0);assert.equal(a.fan(),0);
});
test('invalid NAN, infinity and out-of-range values report fault, reset evidence, latch active',()=>{
  for(const bad of [NaN,Infinity,-41,81]) {
    warm();heat();sample(bad,26000);assert.equal(a.fault(),1);assert.equal(a.active(),1);
    assert.equal(a.count(),0);assert.equal(a.fan(),1);assert.ok(Number.isNaN(a.median()));
    for(let t=28000;t<=36000;t+=2000)sample(24,t);assert.equal(a.active(),1);
    for(let t=38000;t<=46000;t+=2000)sample(24,t);assert.equal(a.active(),0);
  }
});
test('invalid pending sample or scheduling gap restarts confirmation',()=>{
  warm();for(let t=10000;t<=20000;t+=2000)sample(30,t);sample(NaN,22000);
  for(let t=24000;t<=38000;t+=2000)sample(30,t);assert.equal(a.active(),0);
  sample(30,40000);sample(30,42000);assert.equal(a.active(),1);
  warm();for(let t=10000;t<=20000;t+=2000)sample(30,t);sample(30,30000);assert.equal(a.pending(),0);assert.equal(a.count(),1);
});
test('threshold update resets candidate without clearing active hazard',()=>{
  warm();for(let t=10000;t<=22000;t+=2000)sample(30,t);sample(30,24000,28);assert.equal(a.active(),0);
  for(let t=26000;t<=34000;t+=2000)sample(30,t,28);assert.equal(a.active(),1);
  sample(30,36000,35);assert.equal(a.active(),1);
});
test('millis rollover preserves timing',()=>{
  const base=0xffffe000;warm(24,base);for(let t=10000;t<=24000;t+=2000)sample(30,base+t);assert.equal(a.active(),1);
});
test('automatic fan demand remains active without network; explicit manual outputs are tested separately',()=>{
  warm();assert.equal(a.output(0,0,0),0);assert.equal(a.output(0,1,0),1);
  assert.equal(a.output(1,0,1),1);assert.equal(a.output(1,0,0),0);
  heat();assert.equal(a.output(0,0,0),1);assert.equal(a.output(1,0,0),0);
  sample(NaN,26000);assert.equal(a.output(0,0,0),1);assert.equal(a.output(1,0,1),1);
});


test('1 C margin clears at limit minus 1 while the previous 2 C margin holds',()=>{
  for(const margin of [1,2]) {
    warm();heat();
    for(let t=26000;t<=40000;t+=2000)a.sample(26,t,27,margin,10000,10000);
    assert.equal(a.active(),margin===1?0:1);
    assert.equal(a.fan(),margin===1?0:1);
  }
});


test('confirmed heat cools to Warning, retains fan, reheats to Critical and clears only after hysteresis validation',()=>{
  warm();heat();assert.equal(a.severity(),2);
  for(let t=26000;t<=30000;t+=2000)sample(27,t);
  assert.equal(a.recovery_warning(),1);assert.equal(a.severity(),1);assert.equal(a.active(),1);assert.equal(a.fan(),1);
  for(let t=32000;t<=50000;t+=2000)sample(26.5,t);
  assert.equal(a.severity(),1);assert.equal(a.active(),1);assert.equal(a.output(0,0,0),1);
  for(let t=52000;t<=56000;t+=2000)sample(30,t);
  assert.equal(a.severity(),2);assert.equal(a.active(),1);
  for(let t=58000;t<=70000;t+=2000)sample(26,t);
  assert.equal(a.severity(),1);assert.equal(a.active(),1);
  sample(26,72000);assert.equal(a.severity(),0);assert.equal(a.active(),0);assert.equal(a.fan(),0);
});

test('fault, gap or incomplete fresh window cannot downgrade a confirmed hazard',()=>{
  warm();heat();for(let t=26000;t<=30000;t+=2000)sample(27,t);
  assert.equal(a.severity(),1);sample(NaN,32000);assert.equal(a.severity(),2);assert.equal(a.fan(),1);
  for(let t=34000;t<=40000;t+=2000)sample(27,t);
  assert.equal(a.severity(),2);sample(27,42000);assert.equal(a.severity(),1);
  sample(27,50000);assert.equal(a.severity(),2);assert.equal(a.active(),1);
});


test('current 28.5 C limit enters recovery Warning at equality and clears at 27.5 C after 10 seconds',()=>{
 a.reset();const read=(v,t)=>a.sample(v,t,28.5,1,10000,10000);
 for(let t=0;t<=8000;t+=2000)read(24,t);
 for(let t=10000;t<=24000;t+=2000)read(29,t);
 assert.equal(a.severity(),2);assert.equal(a.status(),2);
 for(let t=26000;t<=30000;t+=2000)read(28.5,t);
 assert.equal(a.severity(),1);assert.equal(a.status(),3);assert.equal(a.fan(),1);
 for(let t=32000;t<=44000;t+=2000)read(27.5,t);
 assert.equal(a.severity(),1);assert.equal(a.active(),1);
 read(27.5,46000);assert.equal(a.severity(),0);assert.equal(a.status(),0);assert.equal(a.fan(),0);
});
