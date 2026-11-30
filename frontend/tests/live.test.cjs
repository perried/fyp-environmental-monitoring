const {test}=require('node:test');
const assert=require('node:assert/strict');
const fs=require('node:fs');
const vm=require('node:vm');
const path=require('node:path');

function app() {
  const elements=new Map();
  function element(id){
    if(!elements.has(id))elements.set(id,{id,value:/severity|review|condition|region/.test(id)?'all':'',innerHTML:'',textContent:'',hidden:false,open:false,dataset:{},listeners:{},disabled:false,
      classList:{toggle(){},add(){}},addEventListener(type,fn){(this.listeners[type]??=[]).push(fn);},setAttribute(){},removeAttribute(){},hasAttribute(){return false;},after(){},insertAdjacentHTML(){},focus(){},scrollIntoView(){},contains(){return false;},getBoundingClientRect(){return {width:0,height:0};},showModal(){this.open=true;},close(){this.open=false;}});
    return elements.get(id);
  }
  const current=new Date().toISOString();
  const fixture={site:[{site_id:'SITE001',site_name:'Lab <script>bad</script>',region:'Southern',enabled:1}],node:[{node_id:'NODE001',site_id:'SITE001',node_name:'ESP32',enabled:1,last_seen:current}],sensor:['temperature','humidity','smoke','power'].map((kind,i)=>({sensor_id:'S'+i,node_id:'NODE001',sensor_type:kind,enabled:1,unit:['Ã‚Â°C','%RH','status','status'][i]})),latest:[24,45,0,1].map((value,i)=>({sensor_id:'S'+i,value,event_time:current,received_at:current})),site_settings:[{site_id:'SITE001',temperature:32,humidity_low:30,humidity_high:60,updated_at:current}],alert:[],message_delivery:[],actuator_event:[],link_event:[],latest_link:[],alarm_evaluation:[],threshold_rule:[],bandwidth:[],counts:{site:1,node:1,alert:0},stale_seconds:180,server_time:current,pending_telemetry:0,influx_configured:false};
  fixture.power_state=[{node_id:'NODE001',lost:0,event_time:current}];
  const requests=[],intervals=[];
  const document={getElementById:element,body:element('body'),activeElement:null,querySelector:selector=>selector==='dialog[open]'?null:element(selector),querySelectorAll:()=>[],createElement:tag=>{const el=element('newElement');if(tag==='template')el.content={querySelector:selector=>({innerHTML:selector==='#site-live-summary'?el.innerHTML.split('<div id="site-live-summary">')[1].split('</div><section class="panel">')[0]:el.innerHTML.split('<div id="site-live-details" class="site-detail-grid">')[1].slice(0,-6)})};return el;},addEventListener:(...args)=>element('document').addEventListener(...args)};
  const context=vm.createContext({document,location:{hash:''},window:{matchMedia:()=>({matches:false,addEventListener(){}}),scrollTo(){},addEventListener(){}},ResizeObserver:class{observe(){}},setInterval(fn,ms){intervals.push({fn,ms});},queueMicrotask:fn=>fn(),URLSearchParams,FormData,fetch:async(url,options)=>{requests.push([url,options]);return {ok:true,headers:{get:()=> 'application/json'},json:async()=>fixture};}});
  vm.runInContext(fs.readFileSync(path.join(__dirname,'../live.js'),'utf8'),context);
  return {element,context,fixture,requests,intervals,document,run:code=>vm.runInContext(code,context)};
}

test('connected controller retains original dashboard sections and all sidebar routes',async()=>{
  const a=app();await new Promise(setImmediate);
  assert.equal(a.run('fleet().length'),1);
  assert.match(a.element('parameters').innerHTML,/Temperature/);
  assert.match(a.element('summary').innerHTML,/within limits/);
  for(const route of ['alerts','sites','sites/SITE001','evaluation','trends']){
    a.run(`location.hash='#${route}';route(false)`);
    assert.notEqual(a.run('state.page'),'dashboard');
  }
});
test('overview counts live sites instead of registered sites and retains offline alerts',async()=>{
  const a=app();await new Promise(setImmediate);
  a.fixture.site.push({site_id:'SITE002',site_name:'Offline room',enabled:1});
  a.fixture.node.push({node_id:'NODE002',site_id:'SITE002',enabled:1,last_seen:'2020-01-01T00:00:00Z'});
  a.fixture.power_state.push({node_id:'NODE002',lost:1,event_time:'2020-01-01T00:00:00Z'});
  a.fixture.alert.push({alert_id:'OLD',node_id:'NODE002',alert_type:'MAINS_LOST',severity:'CRITICAL',status:'ACTIVE',event_time:'2020-01-01T00:00:00Z',message:'Unresolved outage'});
  a.run('render()');
  assert.match(a.element('summary').innerHTML,/<strong>1<\/strong> sites live/);
  assert.match(a.element('summary').innerHTML,/<strong>1<\/strong> within limits/);
  assert.match(a.element('summary').innerHTML,/<strong>0<\/strong> with abnormal conditions/);
  assert.match(a.element('summary').innerHTML,/<strong>1<\/strong> offline \/ awaiting/);
  assert.doesNotMatch(a.element('parameters').innerHTML,/<strong>1<\/strong><span>site with mains lost/);
  assert.match(a.element('alert-list').innerHTML,/Unresolved outage/);
  a.fixture.node[0].last_seen='2020-01-01T00:00:00Z';a.run('render()');
  assert.match(a.element('summary').innerHTML,/<strong>0<\/strong> sites live/);
  assert.match(a.element('summary').innerHTML,/<strong>2<\/strong> offline \/ awaiting/);
  a.fixture.node[0].last_seen=new Date().toISOString();a.run('render()');
  assert.match(a.element('summary').innerHTML,/<strong>1<\/strong> sites live/);
});

test('live summary separates samples, partial reporting and API failures',async()=>{
  const a=app();await new Promise(setImmediate);
  a.fixture.site.push({site_id:'SAMPLE',enabled:1,data_source:'sample',sample_reference_at:a.fixture.server_time});
  a.fixture.node.push({node_id:'N2',site_id:'SITE001',enabled:1,last_seen:null});
  a.run('render()');
  assert.match(a.element('summary').innerHTML,/<strong>1<\/strong> sites live/);
  assert.match(a.element('summary').innerHTML,/<strong>1<\/strong> unknown \/ incomplete/);
  assert.match(a.element('summary').innerHTML,/<strong>1<\/strong> sample sites/);
  a.run('state.data.node[1].enabled=0;state.data.latest[2].value=1;render()');
  assert.match(a.element('summary').innerHTML,/<strong>1<\/strong> with abnormal conditions/);
  a.run('state.connected=false;render()');
  assert.match(a.element('summary').innerHTML,/<strong>0<\/strong> sites live/);
  assert.match(a.element('summary').innerHTML,/<strong>1<\/strong> connection unknown/);
  assert.doesNotMatch(a.element('parameters').innerHTML,/smoke-active/);
});

test('focus prioritizes alerts and incomplete sites while preserving explicit inspections',async()=>{
  const a=app();await new Promise(setImmediate);
  a.fixture.site.unshift({site_id:'SITE002',site_name:'Unconnected room',enabled:1});
  a.fixture.node.unshift({node_id:'NODE002',site_id:'SITE002',enabled:1,last_seen:null});
  a.run("state.focus=null;render()");
  assert.equal(a.run('state.focus'),'SITE002');
  assert.match(a.element('focus-note').innerHTML,/SITE002 connection/);
  a.run("state.data.node.find(n=>n.node_id==='NODE001').last_seen=null;render()");
  assert.equal(a.run('state.focus'),'SITE002');
  a.fixture.node.find(n=>n.node_id==='NODE002').last_seen=new Date().toISOString();
  a.run('render()');assert.equal(a.run('state.focus'),'SITE002');
  assert.equal(a.element('focus-status').textContent,'No readings yet');
  a.run("state.focus='SITE001';state.focusManual=true;render()");
  assert.equal(a.run('state.focus'),'SITE001');
  a.fixture.alert.push({alert_id:'A1',node_id:'NODE001',alert_type:'SMOKE',severity:'EMERGENCY',status:'ACTIVE',event_time:a.fixture.server_time,message:'Smoke'});
  a.run('state.focusManual=false;render()');assert.equal(a.run('state.focus'),'SITE001');
});

test('unconfigured and stale readings remain unknown without fabricated diagnostics',async()=>{
  const a=app();await new Promise(setImmediate);
  assert.equal(a.run('fleet()[0].unknown'),false);
  a.run('state.data.site_settings=[]');assert.equal(a.run('fleet()[0].unknown'),true);
  a.run("state.data.latest[0].event_time='2020-01-01T00:00:00Z'");
  assert.equal(a.run("readingText(fleet()[0],'temperature')"),'Unknown');
  a.run("state.data.latest=[];location.hash='#sites/SITE001';route(false)");
  assert.match(a.element('site-page').innerHTML,/Awaiting the first sensor report/);
  assert.doesNotMatch(a.element('site-page').innerHTML,/7\.4|8\.1|180 mA|Load sample/);
});
test('smoke uses readings while mains uses power events',async()=>{
  const a=app();await new Promise(setImmediate);
  assert.equal(a.run("fleet()[0].readings.power.abnormal"),false);
  a.run('state.data.latest[2].value=1;state.data.power_state[0].lost=1');
  assert.equal(a.run("fleet()[0].readings.power.abnormal"),true);
  assert.equal(a.run("fleet()[0].readings.smoke.abnormal"),true);
  a.run('render()');assert.match(a.element('parameters').innerHTML,/smoke-active/);
});

test('power ignores old telemetry, persists until restoration and becomes unknown offline',async()=>{
  const a=app();await new Promise(setImmediate);
  a.run('state.data.power_state=[]');
  assert.equal(a.run('fleet()[0].readings.power.known'),false);
  a.run("state.data.power_state=[{node_id:'NODE001',lost:1,event_time:'2020-01-01T00:00:00Z'}];state.data.latest=state.data.latest.filter(r=>r.sensor_id!=='S3')");
  assert.equal(a.run("readingText(fleet()[0],'power')"),'Lost');
  a.run('state.data.power_state[0].lost=0');
  assert.equal(a.run("readingText(fleet()[0],'power')"),'Present');
  a.run("state.data.node[0].last_seen='2020-01-01T00:00:00Z'");
  assert.equal(a.run("readingText(fleet()[0],'power')"),'Unknown');
});
test('multiple nodes require coverage and cannot hide another node hazard',async()=>{
  const a=app();await new Promise(setImmediate);
  a.run("state.data.node.push({node_id:'N2',site_id:'SITE001',enabled:1,last_seen:state.data.server_time})");
  assert.equal(a.run('fleet()[0].unknown'),true);
  a.run("state.data.power_state.push({...state.data.power_state[0],node_id:'N2'});for(let i=0;i<4;i++){state.data.sensor.push({...state.data.sensor[i],sensor_id:'N2S'+i,node_id:'N2'});state.data.latest.push({...state.data.latest[i],sensor_id:'N2S'+i,value:i===0?40:state.data.latest[i].value});}");
  assert.equal(a.run('fleet()[0].unknown'),false);
  assert.equal(a.run('fleet()[0].readings.temperature.abnormal'),true);
  assert.equal(a.run('fleet()[0].readings.temperature.value'),40);
});
test('single-sensor rooms classify independently and retired sensors do not block coverage',async()=>{
  const a=app();await new Promise(setImmediate);
  a.run("state.data.sensor.push({sensor_id:'OLD-TEMP02',node_id:'NODE001',sensor_type:'temperature',enabled:0});state.data.site.push({...state.data.site[0],site_id:'SITE002',site_name:'Second room'});state.data.node.push({node_id:'NODE002',site_id:'SITE002',enabled:1,last_seen:state.data.server_time});state.data.power_state.push({...state.data.power_state[0],node_id:'NODE002'});state.data.site_settings.push({...state.data.site_settings[0],site_id:'SITE002'});for(let i=0;i<4;i++){state.data.sensor.push({...state.data.sensor[i],sensor_id:'N2S'+i,node_id:'NODE002'});state.data.latest.push({...state.data.latest[i],sensor_id:'N2S'+i,value:i===0?40:state.data.latest[i].value});}");
  assert.equal(a.run('fleet()[0].unknown'),false);
  assert.equal(a.run('fleet()[0].readings.temperature.abnormal'),false);
  assert.equal(a.run('fleet()[1].readings.temperature.abnormal'),true);
  a.run("location.hash='#sites/SITE001';route(false)");
  assert.doesNotMatch(a.element('site-page').innerHTML,/How room monitoring works/);
});
test('acknowledgment sends a persistent API request and does not resolve alerts',async()=>{
  const a=app();await new Promise(setImmediate);
  a.fixture.alert.push({alert_id:'A1',node_id:'NODE001',alert_type:'SMOKE',severity:'EMERGENCY',status:'ACKNOWLEDGED',event_time:a.fixture.server_time,received_at:a.fixture.server_time,message:'Smoke'});
  await a.run("acknowledge('A1')");
  assert.ok(a.requests.some(([url,options])=>url==='/api/alerts/A1/acknowledge'&&options.method==='POST'));
  assert.equal(a.run('alerts().length'),1);
  a.run("state.data.alert[0].status='RESOLVED'");assert.equal(a.run('alerts().length'),0);
});
test('manual clearance asks for a reason, saves it and distinguishes history from recovery',async()=>{
  const a=app();await new Promise(setImmediate);
  a.fixture.alert.push({alert_id:'A1',node_id:'NODE001',alert_type:'HIGH_TEMPERATURE',severity:'CRITICAL',status:'ACKNOWLEDGED',event_time:a.fixture.server_time,received_at:a.fixture.server_time,message:'Old temperature alert'});
  a.run("location.hash='#sites/SITE001';route(false);openClearAlert('A1')");
  assert.match(a.element('site-page').innerHTML,/data-clear-alert="A1"/);
  assert.equal(a.element('clear-alert-dialog').open,true);
  assert.equal(a.run('alerts().length'),1);
  a.element('clear-alert-reason').value='Verified current readings';
  const originalFetch=a.run('fetch');
  a.context.fetch=async(url,options)=>{
    if(url==='/api/alerts/A1/clear'){
      a.requests.push([url,options]);
      Object.assign(a.fixture.alert[0],{status:'RESOLVED',resolution_source:'manual',resolved_at:a.fixture.server_time,clearance_reason:'Verified <readings>'});
      return {ok:true,headers:{get:()=> 'application/json'},json:async()=>a.fixture.alert[0]};
    }
    return originalFetch(url,options);
  };
  const submitter={disabled:false};
  await a.element('clear-alert-form').listeners.submit[0]({preventDefault(){},submitter});
  assert.equal(JSON.parse(a.requests.find(([url])=>url==='/api/alerts/A1/clear')[1].body).reason,'Verified current readings');
  assert.equal(a.element('clear-alert-dialog').open,false);
  assert.equal(submitter.disabled,false);
  assert.equal(a.run('alerts().length'),0);
  a.run("location.hash='#sites/SITE001';route(false)");
  assert.match(a.element('site-page').innerHTML,/Manually cleared/);
  assert.match(a.element('site-page').innerHTML,/Verified &lt;readings&gt;/);
});

test('actuator controls wait for device reports, show interlocks and preserve thresholds',async()=>{
  const a=app();await new Promise(setImmediate);
  a.run("location.hash='#sites/SITE001';route(false)");
  assert.match(a.element('site-page').innerHTML,/Cooling fan/);
  assert.match(a.element('site-page').innerHTML,/Alarm buzzer/);
  await a.run("controlActuator('NODE001','buzzer','OFF')");
  const request=a.requests.find(([url])=>url==='/api/nodes/NODE001/actuators/buzzer');
  assert.equal(JSON.parse(request[1].body).mode,'OFF');
  assert.match(a.element('actuator-feedback').textContent,/Awaiting device acknowledgment/);
  a.fixture.actuator_control=[{node_id:'NODE001',actuator:'buzzer',mode:'OFF',revision:2,applied_revision:1,reported_at:a.fixture.server_time,observed_at:a.fixture.server_time,output_on:0,expires_at:Math.floor(Date.now()/1000)+600}];
  assert.match(a.run("actuatorStatus(fleet()[0].nodes[0],'buzzer')"),/Awaiting device acknowledgment/);
  Object.assign(a.fixture.actuator_control[0],{applied_revision:2,output_on:1,effective_mode:'OFF',override_reason:'smoke_alarm'});
  assert.match(a.run("actuatorStatus(fleet()[0].nodes[0],'buzzer')"),/Smoke detected: buzzer stays on/);
  a.fixture.actuator_control[0].observed_at='2020-01-01T00:00:00Z';
  assert.match(a.run("actuatorStatus(fleet()[0].nodes[0],'buzzer')"),/Device report stale/);
  assert.match(a.run("actuatorStatus(fleet()[0].nodes[0],'buzzer')"),/Unknown/);
  a.element('threshold-form').value='unsaved';
  a.run('state.dirty=true');await a.run('refresh(true)');
  assert.equal(a.element('threshold-form').value,'unsaved');
});

test('site names and messages are escaped in existing site and alert views',async()=>{
  const a=app();await new Promise(setImmediate);
  a.run("location.hash='#sites';route(false)");
  assert.match(a.element('site-results').innerHTML,/&lt;script&gt;/);
  assert.doesNotMatch(a.element('site-results').innerHTML,/<script>/);
});
test('retired Devices and Event history routes open Remote Sites',async()=>{
  const a=app();await new Promise(setImmediate);
  for(const hash of ['#devices','#events']){
    a.run(`location.hash='${hash}';route(false)`);
    assert.equal(a.run('state.page'),'sites');
    assert.equal(a.run('location.hash'),'sites');
    assert.equal(a.element('sites-page').hidden,false);
  }
});

test('API loss marks current data unknown and blocks saving until reconnect',async()=>{
  const a=app();await new Promise(setImmediate);
  a.run("fetch=async()=>{throw new Error('Offline')}");await a.run('refresh()');
  assert.equal(a.run('state.connected'),false);
  assert.equal(a.run('fleet()[0].unknown'),true);
  await assert.rejects(a.run("api('records/site','POST',{})"),/Reconnect/);
});
test('history handles empty and constant series without synthetic values',async()=>{
  const a=app();await new Promise(setImmediate);
  assert.match(a.run('historyMarkup([],{unit:"Ã‚Â°C"})'),/No readings/);
  const chart=a.run("historyMarkup([{_time:'2026-01-01T00:00:00Z',value:'24'},{_time:'2026-01-01T01:00:00Z',value:'24'}],{unit:'Ã‚Â°C'})");
  assert.match(chart,/role="img"/);assert.doesNotMatch(chart,/NaN|Infinity/);
});

test('stored samples use fixed freshness while device sites use current time',async()=>{
  const a=app();await new Promise(setImmediate);
  a.run("state.data.site[0].data_source='sample';state.data.site[0].sample_reference_at='2026-09-08T08:30:00Z';for(const r of state.data.latest)r.event_time='2026-09-08T08:30:00Z'");
  assert.equal(a.run('fleet()[0].unknown'),false);
  a.run("state.data.latest[0].event_time='2026-09-08T08:25:00Z'");
  assert.equal(a.run('fleet()[0].unknown'),true);
  a.run("state.data.site[0].data_source='device';for(const r of state.data.latest)r.event_time='2020-01-01T00:00:00Z'");
  assert.equal(a.run('fleet()[0].unknown'),true);
});
test('sample history labels its source and snapshot alongside stored values',async()=>{
  const a=app();await new Promise(setImmediate);
  const html=a.run("historyMarkup([{_time:'2026-09-08T08:30:00Z',value:24}],{unit:'?C'},{source:'sample',reference_at:'2026-09-08T08:30:00Z'})");
  assert.match(html,/Stored sample readings/);
  assert.match(html,/not live telemetry/);
  assert.match(html,/24/);
});

test('threshold synchronization distinguishes saved, applied, superseded and rejected settings',async()=>{
  const a=app();await new Promise(setImmediate);
  assert.match(a.run('thresholdSync(fleet()[0])'),/Awaiting device acknowledgment/);
  a.run("state.data.node_configuration=[{node_id:'NODE001',revision:1,applied_revision:1,last_error:null}]");
  assert.match(a.run('thresholdSync(fleet()[0])'),/Applied on device/);
  a.run('state.data.node_configuration[0].revision=2');
  assert.match(a.run('thresholdSync(fleet()[0])'),/Awaiting device acknowledgment/);
  a.run("state.data.node_configuration[0].last_error='storage_failed'");
  assert.match(a.run('thresholdSync(fleet()[0])'),/Device rejected settings/);
});


test('automatic polling keeps fetching while thresholds are dirty and preserves the form',async()=>{
  const a=app();await new Promise(setImmediate);
  a.run("location.hash='#sites/SITE001';route(false);state.dirty=true");
  const markup=a.element('site-page').innerHTML;
  const input=a.element('threshold-input');input.value='37';input.tagName='INPUT';a.document.activeElement=input;
  assert.equal(a.intervals[0].ms,2000);
  const count=a.requests.length;
  a.fixture.latest[0].value=33;
  a.intervals[0].fn();await new Promise(setImmediate);
  assert.equal(a.requests.length,count+1);
  assert.equal(a.run('fleet()[0].readings.temperature.value'),33);
  assert.equal(a.element('site-page').innerHTML,markup);
  assert.match(a.element('site-live-summary').innerHTML,/33/);
  assert.doesNotMatch(a.element('site-live-details').innerHTML,/Installed sensors/);
  assert.equal(input.value,'37');assert.equal(a.document.activeElement,input);
  assert.equal(a.run('state.dirty'),true);
});

test('polling pauses in hidden tabs, resumes on visibility, and recovers after API loss',async()=>{
  const a=app();await new Promise(setImmediate);
  a.document.hidden=true;const count=a.requests.length;
  a.intervals[0].fn();await new Promise(setImmediate);assert.equal(a.requests.length,count);
  a.document.hidden=false;
  a.document.getElementById('document').listeners.visibilitychange[0]();await new Promise(setImmediate);
  assert.equal(a.requests.length,count+1);
  a.run("originalFetch=fetch;fetch=async()=>{throw new Error('Offline')}");
  a.intervals[0].fn();await new Promise(setImmediate);
  assert.equal(a.run('state.connected'),false);
  a.run('fetch=originalFetch');a.intervals[0].fn();await new Promise(setImmediate);
  assert.equal(a.run('state.connected'),true);
});


test('Objective 4 distinguishes pending, confirmed, fault and stale algorithm reports',async()=>{
  const a=app();await new Promise(resolve=>setImmediate(resolve));
  a.fixture.temperature_state=[{node_id:'NODE001',event_time:new Date().toISOString(),raw_c:38,filtered_c:37,
    status:'PENDING',active:0,fan_on:0,severity:'NONE',last_alarm_epoch:0}];
  a.run("state.data.temperature_state="+JSON.stringify(a.fixture.temperature_state));
  assert.equal(a.run("fleet()[0].readings.temperature.abnormal"),false);
  assert.match(a.run("temperatureDiagnostics(fleet()[0])"),/Pending temperature confirmation/);
  assert.equal(a.run("siteCondition(fleet()[0])"),'Confirming temperature');
  assert.equal(a.run("fleet()[0].unknown"),true);
  a.run("state.data.temperature_state[0].status='ALARM';state.data.temperature_state[0].active=1;state.data.temperature_state[0].fan_on=1;state.data.temperature_state[0].severity='CRITICAL'");
  assert.equal(a.run("fleet()[0].readings.temperature.abnormal"),true);
  assert.match(a.run("temperatureDiagnostics(fleet()[0])"),/Confirmed high-temperature alarm/);
  a.run("state.data.temperature_state[0].status='SENSOR_FAULT';state.data.temperature_state[0].raw_c=null;state.data.temperature_state[0].filtered_c=null");
  assert.equal(a.run("fleet()[0].readings.temperature.known"),false);
  assert.equal(a.run("fleet()[0].readings.temperature.abnormal"),true);
  assert.match(a.run("temperatureDiagnostics(fleet()[0])"),/Sensor fault/);
  a.run("state.data.temperature_state[0].event_time='2020-01-01T00:00:00Z'");
  assert.match(a.run("temperatureDiagnostics(fleet()[0])"),/Last known \/ offline/);
});

test('store-forward alert preserves event/receipt times and marks unknown UTC and simulation',async()=>{
 const a=app();await new Promise(setImmediate);
 a.fixture.alert.push({alert_id:'O2',node_id:'NODE001',alert_type:'SMOKE',severity:'EMERGENCY',priority:1,status:'ACTIVE',event_time:'2026-01-01T00:00:00Z',received_at:a.fixture.server_time,message:'SIMULATED fire',simulated:1});
 a.run("state.recordId='O2';renderRecord()");
 assert.match(a.element('record-body').innerHTML,/Received at NOC/);assert.match(a.element('record-body').innerHTML,/SIMULATED event/);
 a.fixture.alert[0].clock_quality='unknown';a.fixture.alert[0].event_uptime_ms=1200;
 a.run('renderRecord()');assert.match(a.element('record-body').innerHTML,/UTC unknown/);assert.match(a.element('record-body').innerHTML,/Unknown \(device UTC unavailable\)/);
 a.run('render()');assert.match(a.element('alerts').innerHTML||a.run('eventMarkup(alerts()[0])'),/UTC unknown/);
});


test('site events combine and order site-scoped records with explicit unknown clocks and closure',async()=>{
  const a=app();await new Promise(setImmediate);
  a.fixture.alert.push({alert_id:'ACTIVE',node_id:'NODE001',alert_type:'SMOKE',severity:'EMERGENCY',status:'ACTIVE',event_time:'2026-11-20T10:00:00Z',message:'Pinned hazard'},
    {alert_id:'CLOSED',node_id:'NODE001',alert_type:'HIGH_TEMPERATURE',severity:'CRITICAL',status:'RESOLVED',event_time:'2026-11-20T09:00:00Z',resolved_at:'2026-11-20T12:00:00Z',resolution_source:'manual',message:'Old heat',clearance_reason:'Checked <script>room</script>'});
  a.fixture.actuator_event.push({event_id:'ACT',node_id:'NODE001',actuator_type:'fan',action:'ON',event_time:'2026-11-20T11:00:00Z',reason:'Cooling'},
    {event_id:'OTHER',node_id:'OTHER',actuator_type:'fan',action:'OFF',event_time:'2026-11-20T15:00:00Z',reason:'Other site'});
  a.fixture.link_event.push({event_id:'LINK',node_id:'NODE001',event_type:'LINK_RESTORED',clock_quality:'unknown',event_uptime_ms:123,event_time:'1970-01-01T00:00:00Z',received_at:'2026-11-20T13:00:00Z',details:'Reconnected'});
  assert.deepEqual(Array.from(a.run('siteEventRows(fleet()[0]).map(r=>r.event_id||r.alert_id)')),['LINK','CLOSED','ACT','ACTIVE','CLOSED']);
  const html=a.run('siteEventsPanel(fleet()[0],alerts())');
  assert.match(html,/UTC unknown.*uptime 123 ms/);
  assert.match(html,/Manually cleared/);
  assert.match(html,/Checked &lt;script&gt;room&lt;\/script&gt;/);
  assert.doesNotMatch(html,/Other site/);
  assert.match(html,/data-ack="ACTIVE"/);
  a.run("siteEventView('SITE001').filter='actuation'");
  const filtered=a.run('siteEventsPanel(fleet()[0],alerts())');
  assert.match(filtered,/Pinned hazard/);
  assert.match(filtered,/Cooling/);
  assert.doesNotMatch(filtered,/Reconnected|Old heat/);
  a.run("location.hash='#sites/SITE001';route(false);render(true)");
  assert.equal(a.run('state.siteEvents.filter'),'actuation');
  assert.equal(a.run("siteEventView('OTHER').filter"),'all');
});

test('site timeline paginates loaded history and clamps pages after updates',async()=>{
  const a=app();await new Promise(setImmediate);
  for(let i=0;i<25;i++)a.fixture.actuator_event.push({event_id:'E'+i,node_id:'NODE001',actuator_type:'fan',action:'ON',event_time:new Date(Date.now()-i*1000).toISOString()});
  assert.match(a.run('siteEventsPanel(fleet()[0],[])'),/1–20 of 25/);
  a.run("siteEventView('SITE001').page=2");
  assert.match(a.run('siteEventsPanel(fleet()[0],[])'),/21–25 of 25/);
  a.fixture.actuator_event.splice(5);
  assert.match(a.run('siteEventsPanel(fleet()[0],[])'),/1–5 of 5/);
  assert.equal(a.run('state.siteEvents.page'),1);
});


test('demo connectivity expires independently of 60-second sensor reports',async()=>{
  const a=app();await new Promise(setImmediate);
  a.fixture.node_offline_seconds=15;
  a.fixture.latest.forEach(r=>r.event_time=new Date(Date.now()-60000).toISOString());
  a.fixture.node[0].last_seen=new Date(Date.now()-14000).toISOString();
  assert.equal(a.run('siteConnectivity(fleet()[0]).label'),'Live');
  assert.equal(a.run('fresh(state.data.latest[0])'),true);
  a.fixture.node[0].last_seen=new Date(Date.now()-16000).toISOString();
  a.run('render()');
  assert.equal(a.run('siteConnectivity(fleet()[0]).label'),'Offline');
  assert.match(a.element('summary').innerHTML,/<strong>0<\/strong> sites live/);
  delete a.fixture.node_offline_seconds;
  assert.equal(a.run('siteConnectivity(fleet()[0]).label'),'Offline');
  a.fixture.node_offline_seconds=30;
  assert.equal(a.run('siteConnectivity(fleet()[0]).label'),'Live');
  a.fixture.node[0].last_seen=new Date().toISOString();
  assert.equal(a.run('siteConnectivity(fleet()[0]).label'),'Live');
});


test('two severity categories normalize legacy records and sort Critical by event time',async()=>{
  const a=app();await new Promise(setImmediate);
  for(const [id,severity,time,status] of [['warn','WARNING','08:00','ACTIVE'],['new','CRITICAL','10:00','ACTIVE'],['old','EMERGENCY','09:00','ACKNOWLEDGED'],['past','EMERGENCY','07:00','RESOLVED']]){
    a.fixture.alert.push({alert_id:id,node_id:'NODE001',alert_type:'SMOKE',severity,status,event_time:`2026-11-20T${time}:00Z`,message:id});
  }
  a.run('render()');
  assert.equal(a.run('alerts().map(a=>a.id).join(",")'),'old,new,warn');
  assert.equal(a.run('all("alert").find(a=>a.alert_id==="past").severity'),'CRITICAL');
  assert.match(a.element('severity-summary').innerHTML,/<strong>2<\/strong> critical/);
  assert.match(a.element('severity-summary').innerHTML,/<strong>1<\/strong> warning/);
  assert.doesNotMatch(a.element('severity-summary').innerHTML,/emergency/i);
  assert.doesNotMatch(a.element('queue-stats').innerHTML,/emergency/i);
  assert.doesNotMatch(fs.readFileSync(path.join(__dirname,'../index.html'),'utf8'),/<option>Emergency/);
});


test('humidity is display-only at high or low values and legacy humidity alerts stay out of operational views',async()=>{
  const a=app();await new Promise(setImmediate);
  a.fixture.alert.push({alert_id:'humid-old',node_id:'NODE001',alert_type:'HUMIDITY_OUT_OF_RANGE',severity:'WARNING',status:'ACTIVE',event_time:a.fixture.server_time,message:'Historical humidity warning'});
  for(const value of [65.9,10]) {
    a.fixture.latest.find(r=>r.sensor_id==='S1').value=value;
    a.run('render()');
    assert.equal(a.run('fleet()[0].abnormal'),false);
    assert.equal(a.run('siteCondition(fleet()[0])'),'Within limits');
    assert.equal(a.run('alerts().length'),0);
    assert.equal(a.run('siteEventRows(fleet()[0]).length'),0);
    assert.match(a.element('focus-metrics').innerHTML,/reading-display-only/);
    assert.match(a.element('focus-metrics').innerHTML,new RegExp(String(value).replace('.','\\.')));
    assert.match(a.element('focus-metrics').innerHTML,/Display only/);
    assert.match(a.element('parameters').innerHTML,/sites? reporting humidity/);
    assert.doesNotMatch(a.element('alert-list').innerHTML,/Historical humidity warning/);
  }
  assert.equal(a.fixture.alert.length,1); // Retain source/history; no deletion or clearance.
  a.fixture.alert.push({alert_id:'power',node_id:'NODE001',alert_type:'POWER_LOSS',severity:'CRITICAL',status:'ACTIVE',event_time:a.fixture.server_time,message:'Mains lost'});
  assert.equal(a.run('alerts().length'),1);
  assert.equal(a.run('alerts()[0].id'),'power');
});

test('missing or stale humidity does not make healthy alarm channels unknown',async()=>{
  const a=app();await new Promise(setImmediate);
  a.fixture.latest.find(r=>r.sensor_id==='S1').event_time='2020-01-01T00:00:00Z';
  for(const missing of [false,true]) {
    if(missing)a.fixture.latest=a.fixture.latest.filter(r=>r.sensor_id!=='S1');
    a.run('render()');
    assert.equal(a.run('fleet()[0].readings.humidity.known'),false);
    assert.equal(a.run('fleet()[0].unknown'),false);
    assert.equal(a.run('siteCondition(fleet()[0])'),'Within limits');
  }
  a.fixture.latest.find(r=>r.sensor_id==='S0').event_time='2020-01-01T00:00:00Z';
  assert.equal(a.run('fleet()[0].unknown'),true);
  assert.doesNotMatch(fs.readFileSync(path.join(__dirname,'../index.html'),'utf8'),/<option value="humidity">/);
});


test('temperature recovery is Warning while the heat latch and cooling remain active',async()=>{
 const a=app();await new Promise(setImmediate);
 a.fixture.temperature_state=[{node_id:'NODE001',event_time:a.fixture.server_time,status:'RECOVERING',active:1,fan_on:1,severity:'WARNING',raw_c:28,filtered_c:28,last_alarm_epoch:1}];
 a.fixture.alert.push({alert_id:'cool',node_id:'NODE001',alert_type:'HIGH_TEMPERATURE',severity:'WARNING',status:'ACTIVE',event_time:a.fixture.server_time,message:'Cooling; recovery pending'});
 a.run('render()');
 assert.equal(a.run('fleet()[0].readings.temperature.severity'),'warning');
 assert.equal(a.run('fleet()[0].abnormal'),true);
 assert.match(a.element('focus-metrics').innerHTML,/reading-warning/);
 assert.equal(a.run('alerts()[0].severity'),'WARNING');
 a.fixture.alert.push({alert_id:'previous-critical',node_id:'NODE001',alert_type:'HIGH_TEMPERATURE',severity:'CRITICAL',status:'RESOLVED',event_time:'2026-01-01T00:00:00Z',resolved_at:a.fixture.server_time,message:'Confirmed heat'});
 assert.equal(a.run('siteEventRows(fleet()[0]).find(e=>e.alert_id==="previous-critical"&&e.stage==="closed").title'),'Severity changed to Warning');
 assert.match(a.run('siteEventsPanel(fleet()[0],alerts())'),/Changed to Warning/);
 assert.match(a.run('temperatureDiagnostics(fleet()[0])'),/recovery warning/);
 a.fixture.node.push({node_id:'NODE002',site_id:'SITE001',enabled:1,last_seen:a.fixture.server_time});
 a.fixture.temperature_state.push({node_id:'NODE002',event_time:a.fixture.server_time,status:'ALARM',active:1,fan_on:1,severity:'CRITICAL',raw_c:35,filtered_c:35,last_alarm_epoch:1});
 assert.equal(a.run('fleet()[0].readings.temperature.severity'),'critical');
 assert.equal(a.run('fleet()[0].readings.temperature.value'),35);
});


test('Manage site edits temperature only and submits existing humidity settings unchanged',async()=>{
 const a=app();await new Promise(setImmediate);
 a.fixture.site_settings[0].humidity_low=13.5;a.fixture.site_settings[0].humidity_high=87.25;
 a.run("location.hash='#sites/SITE001';route(false)");
 const html=a.run('siteManagement(fleet()[0])');
 assert.match(html,/name="temperature"/);
 assert.doesNotMatch(html,/name="humidity_|Humidity reference/);
 a.context.FormData=class{get(name){return name==='temperature'?'29.5':null;}};
 await a.element('site-page').listeners.submit[0]({target:{id:'threshold-form'},preventDefault(){},submitter:{disabled:false}});
 const request=a.requests.find(([url,options])=>url==='/api/sites/SITE001/settings'&&options?.method==='POST');
 assert.ok(request);
 assert.deepEqual(JSON.parse(request[1].body),{temperature:29.5,humidity_low:13.5,humidity_high:87.25});
 assert.throws(()=>a.run('temperatureSettings("SITE001", "")'),/temperature/);
});


test('smoke remains abnormal and visibly latched when sensor readings return clear',async()=>{
 const a=app();await new Promise(setImmediate);
 a.fixture.alert.push({alert_id:'smoke-latch',node_id:'NODE001',alert_type:'SMOKE',severity:'CRITICAL',status:'ACTIVE',event_time:a.fixture.server_time,message:'Confirmed smoke'});
 a.fixture.latest.find(r=>r.sensor_id==='S2').value=0;a.run('render()');
 assert.equal(a.run('fleet()[0].readings.smoke.latched'),true);
 assert.equal(a.run('fleet()[0].readings.smoke.abnormal'),true);
 assert.match(a.element('focus-metrics').innerHTML,/Alarm latched/);
 assert.match(a.element('focus-metrics').innerHTML,/Sensor clear · manual clear required/);
 assert.match(a.run('actuatorControls(fleet()[0])'),/Silence \(5 min\)/);
 a.run('openClearAlert("smoke-latch")');
 assert.match(a.element('clear-alert-explanation').textContent,/device-confirmed reset/);
 assert.match(a.element('confirm-clear-alert').textContent,/stop buzzer/);
});

test('manual smoke clear stays active while device reset is pending or rejected',async()=>{
 const a=app();await new Promise(setImmediate);
 a.fixture.alert.push({alert_id:'smoke-latch',node_id:'NODE001',alert_type:'SMOKE',severity:'CRITICAL',status:'ACTIVE',event_time:a.fixture.server_time,message:'Confirmed smoke'});
 a.fixture.smoke_reset=[{node_id:'NODE001',alert_id:'smoke-latch',revision:1,applied_revision:null,last_error:null,expires_at:Math.floor(Date.now()/1000)+300}];
 const original=a.context.fetch;
 a.context.fetch=async(url,options)=>url==='/api/alerts/smoke-latch/clear'?{ok:true,headers:{get:()=> 'application/json'},json:async()=>({clear_pending:true})}:original(url,options);
 a.run('openClearAlert("smoke-latch")');a.element('clear-alert-reason').value='Inspected the room';
 await a.element('clear-alert-form').listeners.submit[0]({preventDefault(){},submitter:{disabled:false}});
 assert.equal(a.run('alerts().length'),1);
 assert.match(a.element('announcement').textContent,/remains active until the node confirms/);
 assert.match(a.run('smokeResetNote(all("alert")[0])'),/awaiting device confirmation/);
 a.fixture.smoke_reset[0].last_error='smoke_not_clear';
 assert.match(a.run('smokeResetNote(all("alert")[0])'),/not applied: smoke not clear/);
 assert.equal(a.run('alerts().length'),1);
});
