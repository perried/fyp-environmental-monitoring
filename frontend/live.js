'use strict';
// Connected data and actions for the existing dashboard shell.
const $ = id => document.getElementById(id);
const esc = value => String(value ?? '—').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const icon = name => `<span class="material-symbols-outlined" aria-hidden="true">${name}</span>`;
const definitions = {
  temperature:{label:'Temperature',icon:'device_thermostat',problem:'above limit',severity:'Critical',unit:'°C'},
  humidity:{label:'Humidity',icon:'humidity_percentage',problem:'reporting humidity',severity:'Warning',unit:'% RH'},
  smoke:{label:'Smoke',icon:'detector_smoke',problem:'with smoke detected',severity:'Critical',unit:''},
  power:{label:'Mains power',icon:'electrical_services',problem:'with mains lost',severity:'Critical',unit:''}
};
const keys = Object.keys(definitions);
const conditionKeys = keys.filter(key=>key!=='humidity');
const state = {data:null,connected:false,page:'dashboard',siteId:null,focus:null,alertPage:1,sitePage:1,hours:1,recordId:null,editor:null,history:null,historyRequest:0,dirty:false};
const rank = {CRITICAL:0,WARNING:1};
const titleCase = value => value ? value[0]+value.slice(1).toLowerCase() : '';
const eventLabel = event => event.clock_quality==='unknown'?'UTC unknown (uptime '+event.event_uptime_ms+' ms)':dateLabel(event.event_time);
const dateLabel = value => value ? new Date(value).toLocaleString('en-GB',{timeZone:'Africa/Blantyre',day:'2-digit',month:'short',hour:'2-digit',minute:'2-digit'})+' CAT' : 'Never';
const status = (label,type='') => `<span class="status ${esc(type)}">${esc(label)}</span>`;
const empty = (title,note) => `<div class="empty-state">${icon('info')}<h3>${esc(title)}</h3><p>${esc(note)}</p></div>`;
const stat = (label,value,note) => `<article class="parameter-card"><h3 class="parameter-label">${esc(label)}</h3><div class="parameter-value"><strong>${esc(value)}</strong></div><p class="parameter-note">${esc(note)}</p></article>`;
const panel = (title,note,body,action='') => `<section class="panel"><div class="panel-header"><div><h2>${esc(title)}</h2><p>${esc(note)}</p></div>${action}</div>${body}</section>`;
const siteLink = id => `<a class="text-link mono" href="#sites/${encodeURIComponent(id)}">${esc(id)}</a>`;
const all = table => (state.data?.[table] ?? []).map(row => row.severity === 'EMERGENCY' ? {...row, original_severity:row.severity, severity:'CRITICAL'} : row);
function table(columns,rows,note='No records have been received yet.') {
  if(!rows.length)return empty('No records to show',note);
  return `<table class="data-table"><thead><tr>${columns.map(c=>`<th scope="col">${esc(c[0])}</th>`).join('')}</tr></thead><tbody>${rows.map(row=>`<tr>${columns.map(([label,key,format])=>`<td data-label="${esc(label)}">${format?format(row):esc(row[key])}</td>`).join('')}</tr>`).join('')}</tbody></table>`;
}
function details(rows) {return `<dl class="detail-list">${rows.map(([label,value])=>`<div><dt>${esc(label)}</dt><dd>${esc(value)}</dd></div>`).join('')}</dl>`;}
function parameterKey(type) {
  const text=String(type).toUpperCase();
  return text.includes('TEMP')?'temperature':text.includes('HUMID')?'humidity':text.includes('SMOKE')||text.includes('FIRE')?'smoke':text.includes('POWER')||text.includes('MAINS')?'power':'link';
}
function smokeResetNote(event) {
  if(event.alert_type!=='SMOKE')return '';
  const request=all('smoke_reset').find(r=>r.node_id===event.node_id&&r.alert_id===event.alert_id);
  if(!request)return 'Smoke alarm latched · manual clear required';
  if(request.last_error)return 'Smoke reset not applied: '+request.last_error.replaceAll('_',' ')+'. Check the node before retrying.';
  if(request.applied_revision!==request.revision)return request.expires_at*1000<=Date.now()?'Reset request expired; request manual clear again.':'Manual clear requested · awaiting device confirmation';
  return '';
}
function alerts() {
  const nodes = new Map(all('node').map(n=>[n.node_id,n]));
  return all('alert').filter(a=>a.status!=='RESOLVED'&&parameterKey(a.alert_type)!=='humidity').map(a=>({...a,id:a.alert_id,siteId:nodes.get(a.node_id)?.site_id,key:parameterKey(a.alert_type)})).sort((a,b)=>rank[a.severity]-rank[b.severity]||a.event_time.localeCompare(b.event_time));
}
function nodeSite(nodeId) {const node=all('node').find(n=>n.node_id===nodeId);return all('site').find(s=>s.site_id===node?.site_id);}
function referenceTime(nodeId) {const site=nodeSite(nodeId);return site?.data_source==='sample'?Date.parse(site.sample_reference_at):Date.now();}
function fresh(reading) {
  if(!state.connected||!reading)return false;
  const nodeId=reading.node_id??all('sensor').find(s=>s.sensor_id===reading.sensor_id)?.node_id;
  const age=referenceTime(nodeId)-Date.parse(reading.event_time);
  return age>=-(state.data.clock_skew_tolerance_seconds??0)*1000&&age<=state.data.stale_seconds*1000;
}
function siteConnectivity(site) {
  if(!site.enabled)return {label:'Inactive',type:'unknown',note:'Site is deactivated'};
  if(site.data_source==='sample')return {label:'Sample',type:'unknown',note:'Stored demonstration, not a live connection'};
  if(!state.connected)return {label:'Unknown',type:'unknown',note:'Dashboard cannot reach the server'};
  const nodes=site.nodes.filter(n=>n.enabled);
  if(!nodes.length)return {label:'Not connected',type:'unknown',note:'No enabled monitoring nodes'};
  const seen=nodes.map(n=>Date.parse(n.last_seen)).filter(Number.isFinite);
  const now=Date.now(),timeout=state.data.node_offline_seconds??15;
  const live=seen.filter(at=>now-at>=0&&now-at<=timeout*1000).length;
  const label=live===nodes.length?'Live':live?'Partly live':seen.length?'Offline':'Awaiting connection';
  const last=seen.length?dateLabel(new Date(Math.max(...seen)).toISOString()):'Never';
  return {label,type:live===nodes.length?'normal':live?'warning':'unknown',
    note:`${live}/${nodes.length} nodes live · Last received: ${last} · Offline after ${timeout}s without messages`};
}
function connectivityMarkup(site) {
  const connection=siteConnectivity(site);
  return `<span title="${esc(connection.note)}">${status(connection.label,connection.type)}</span><span class="cell-sub">${esc(connection.note)}</span>`;
}
function fleet() {
  const latest = new Map(all('latest').map(r=>[r.sensor_id,r]));
  return all('site').map(record=>{
    const nodes=all('node').filter(n=>n.site_id===record.site_id&&n.enabled);
    const sensors=all('sensor').filter(s=>s.enabled&&nodes.some(n=>n.node_id===s.node_id));
    const limits=all('site_settings').find(s=>s.site_id===record.site_id);
    const readings={};
    for(const key of keys){
      if(key==='power'&&record.data_source!=='sample'){
        const events=nodes.map(n=>{
          const event=all('power_state').find(p=>p.node_id===n.node_id);
          return event?{...event,live:fresh({node_id:n.node_id,event_time:n.last_seen})}:null;
        });
        const found=events.filter(Boolean);
        const selected=found.find(e=>e.lost)??found[0];
        readings.power={value:selected?(selected.lost?0:1):undefined,observedAt:selected?.event_time,
          known:!!record.enabled&&nodes.length>0&&found.length===nodes.length&&found.every(e=>e.live),
          classified:true,abnormal:!!record.enabled&&found.some(e=>e.lost)};
        continue;
      }
      if(key==='temperature'&&record.data_source!=='sample') {
        const reports=nodes.map(n=>all('temperature_state').find(t=>t.node_id===n.node_id));
        if(reports.some(Boolean)) {
          const found=reports.filter(Boolean), selected=found.find(t=>t.active&&t.severity!=='WARNING')||found.find(t=>t.active)||found.find(t=>t.status==='SENSOR_FAULT')||found[0];
          const known=!!record.enabled&&reports.length>0&&reports.every(t=>t&&fresh(t)&&!['SENSOR_FAULT','WARMUP'].includes(t.status));
          readings.temperature={value:selected.raw_c??undefined,observedAt:selected.event_time,known,classified:true,
            abnormal:!!record.enabled&&found.some(t=>t.active),severity:found.some(t=>t.active&&t.severity!=='WARNING')?'critical':'warning',confirming:found.some(t=>fresh(t)&&t.status==='PENDING'),diagnostics:found};
          continue;
        }
      }
      const expected=sensors.filter(s=>s.sensor_type===key);
      const found=expected.map(s=>({...latest.get(s.sensor_id),node_id:s.node_id})).filter(r=>r.event_time);
      const complete=record.enabled&&nodes.length>0&&nodes.every(n=>expected.some(s=>s.node_id===n.node_id))&&found.length===expected.length&&found.every(fresh);
      const high=limits?.temperature;
      const classified=key==='humidity'||key==='smoke'||key==='power'||!!limits;
      const alarm=r=>key==='temperature'?r.value>high:key==='humidity'?false:key==='smoke'?r.value===1:r.value===0;
      const selected=key==='temperature'?[...found].sort((a,b)=>b.value-a.value)[0]:found.find(alarm)??found[0];
      readings[key]={value:selected?.value,observedAt:selected?.event_time,known:!!complete,classified,abnormal:!!complete&&classified&&found.some(alarm)};
    }
    const latchedSmoke=record.enabled&&all('alert').some(a=>a.alert_type==='SMOKE'&&a.status!=='RESOLVED'&&nodes.some(n=>n.node_id===a.node_id));
    readings.smoke.latched=!!latchedSmoke;
    readings.smoke.abnormal=readings.smoke.abnormal||!!latchedSmoke;
    const observed=[...sensors.map(s=>latest.get(s.sensor_id)?.event_time),...nodes.map(n=>all('temperature_state').find(t=>t.node_id===n.node_id)?.event_time)].filter(Boolean).sort();
    const abnormal=conditionKeys.some(k=>readings[k].abnormal);
    const unknown=!record.enabled||readings.temperature.confirming||conditionKeys.some(k=>!readings[k].known||!readings[k].classified);
    return {...record,id:record.site_id,name:record.site_name,region:record.region||'Unassigned',nodes,sensors,limits,readings,unknown,abnormal,pending:!observed.length,observedAt:observed.at(-1)};
  });
}
function readingText(site,key,last=false) {
  const r=site.readings[key];
  if(!r || r.value===undefined || (!last&&!r.known))return 'Unknown';
  return key==='temperature'?`${Number(r.value).toFixed(1)} °C`:key==='humidity'?`${r.value}% RH`:key==='smoke'?(r.value?'Detected':r.latched?'Alarm latched':'Clear'):(r.value?'Present':'Lost');
}
function ruleText(site,key) {
  if(key==='temperature')return site.limits?`High limit: ${site.limits.temperature} °C`:'Temperature limit not configured';
  if(key==='humidity')return 'Display only';
  return key==='smoke'?(site.readings.smoke.latched?(site.readings.smoke.value?'Manual clear required':'Sensor clear · manual clear required'):'Smoke detection'):'Mains supply';
}
function focusReading(site,key) {
  const r=site.readings[key];
  if(!r.known||r.value===undefined)return 'Unknown';
  if(key==='temperature')return `${Number(r.value).toFixed(1)}<small>°C</small>`;
  if(key==='humidity')return `${esc(r.value)}<small>% RH</small>`;
  return esc(readingText(site,key));
}
function siteCondition(site) {return !site.enabled?'Deactivated':site.abnormal?'Abnormal':site.readings.temperature.confirming?'Confirming temperature':site.unknown?'Unknown / unconfigured':'Within limits';}
async function api(path,method='GET',body) {
  if(method!=='GET'&&!state.connected)throw new Error('Reconnect to the server before saving changes.');
  const response=await fetch('/api/'+path,{method,headers:body?{'Content-Type':'application/json'}:{},body:body?JSON.stringify(body):undefined});
  if(!(response.headers.get('content-type')||'').includes('application/json'))throw new Error('Start python backend/server.py and open http://127.0.0.1:8765/.');
  const result=await response.json();
  if(!response.ok)throw new Error(result.error||'Request failed.');
  return result;
}
let loading=false;
async function refresh(background=false) {
  if(loading)return;
  loading=true;$('refresh-data').disabled=true;
  try{
    const data=await api('snapshot');state.data=data;state.connected=true;
    if(state.page==='trends'&&!background){state.history=null;state.historyRequest++;}
    $('connection-badge').textContent='Connected ? auto-updating';$('connection-badge').title='Checks for new telemetry every 2 seconds';
    const samples=all('site').filter(s=>s.data_source==='sample');
    $('sample-badge').hidden=!samples.length;
    $('sample-badge').textContent=`${samples.length} sample sites`;
    $('sample-badge').title=samples.length?`Stored snapshot: ${dateLabel(samples[0].sample_reference_at)}. These are not live readings.`:'';
    document.querySelector('.page-footer').innerHTML=`<span>${samples.length?`${samples.length} sample sites · snapshot ${esc(dateLabel(samples[0].sample_reference_at))} · ${all('site').length-samples.length} other sites`:'Device telemetry · CAT (UTC+02:00)'}</span><span>${samples.length?'Sample changes persist · no mode switching':'Updates automatically every 2 seconds'}</span>`;
    $('data-notice').hidden=true;
    document.querySelectorAll('.snapshot').forEach(e=>e.textContent=`Updated ${dateLabel(data.server_time)}`);
    const region=$('site-region').value;
    $('site-region').innerHTML='<option value="all">All regions</option>'+[...new Set(all('site').map(s=>s.region||'Unassigned'))].sort().map(r=>`<option>${esc(r)}</option>`).join('');
    $('site-region').value=[...new Set(all('site').map(s=>s.region||'Unassigned'))].includes(region)?region:'all';
    render(background);
  }catch(error){
    state.connected=false;$('connection-badge').textContent='Disconnected';
    $('data-notice').hidden=false;$('data-notice').textContent=error.message+' Current conditions are unknown. Retrying automatically; Refresh is also available.';
    render(background);
  }finally{loading=false;$('refresh-data').disabled=false;}
}
function render(background=false) {
  const sites=fleet(),events=alerts();
  if(!state.focusManual||!sites.some(s=>s.id===state.focus)){
    state.focusManual=false;
    state.focus=events[0]?.siteId??sites.find(s=>s.enabled&&s.abnormal)?.id??sites.find(s=>s.enabled&&s.unknown)?.id??sites.find(s=>['Live','Partly live'].includes(siteConnectivity(s).label))?.id??sites.find(s=>s.enabled)?.id??sites[0]?.id??null;
  }
  $('nav-count').textContent=events.length;
  // Keep focused filters and trend queries intact during automatic updates.
  const editing=state.dirty||['INPUT','SELECT','TEXTAREA'].includes(document.activeElement?.tagName);
  if(background&&state.page!=='site'&&(editing||state.page==='trends'))return;
  if(state.page==='dashboard')renderOverview(sites,events);
  if(state.page==='alerts')renderQueue(events);
  if(state.page==='sites')renderSites(sites,events);
  if(state.page==='site')renderSite(sites.find(s=>s.id===state.siteId),background);
  if(['evaluation','trends'].includes(state.page))renderExtension();
  if($('record-detail').open)renderRecord();
  if($('detail').open)renderAlertDialog();
}
function eventMarkup(event,inDialog=false) {
  const acknowledged=event.status==='ACKNOWLEDGED';
  return `<article class="alert-item"><div class="alert-top">${status(titleCase(event.severity),event.severity.toLowerCase())}${siteLink(event.siteId)}<time datetime="${esc(event.event_time)}">${esc(eventLabel(event))}</time></div><div class="alert-bottom"><div><h3>${esc(event.alert_type.replaceAll('_',' '))}${acknowledged?' · acknowledged':''}</h3><p>${esc(event.message)}</p>${smokeResetNote(event)?`<p class="section-note">${esc(smokeResetNote(event))}</p>`:''}</div><div class="alert-actions"><button data-focus="${esc(event.siteId)}">${state.focus===event.siteId?'In focus':'Inspect'}</button>${inDialog?`<button data-ack="${esc(event.id)}" ${acknowledged?'disabled':''}>${acknowledged?'Acknowledged':'Acknowledge'}</button><button data-clear-alert="${esc(event.id)}">Clear alert</button>`:''}</div></div></article>`;
}
function renderOverview(sites,events) {
  const enabled=sites.filter(s=>s.enabled),devices=enabled.filter(s=>s.data_source!=='sample');
  const live=devices.filter(s=>['Live','Partly live'].includes(siteConnectivity(s).label));
  const abnormal=live.filter(s=>keys.some(k=>s.readings[k].known&&s.readings[k].classified&&s.readings[k].abnormal));
  const normal=live.filter(s=>!s.unknown&&!s.abnormal),unknown=live.filter(s=>!normal.includes(s)&&!abnormal.includes(s));
  const unavailable=devices.length-live.length,samples=enabled.length-devices.length;
  $('summary').innerHTML=`<span><strong>${live.length}</strong> sites live</span><span class="normal-summary"><strong>${normal.length}</strong> within limits</span><span class="abnormal-summary"><strong>${abnormal.length}</strong> with abnormal conditions</span><span class="unknown-summary"><strong>${unknown.length}</strong> unknown / incomplete</span><span><strong>${unavailable}</strong> ${state.connected?'offline / awaiting':'connection unknown'}</span>${samples?`<span><strong>${samples}</strong> sample sites</span>`:''}`;
  $('parameters').innerHTML=keys.map(key=>{
    const definition=definitions[key],reporting=live.filter(s=>s.readings[key].known&&s.readings[key].classified),count=key==='humidity'?reporting.length:reporting.filter(s=>s.readings[key].abnormal).length,known=reporting.length;
    const style=key==='humidity'?'':count?(key==='smoke'?' smoke-active':` urgent condition-${definition.severity.toLowerCase()}`):(known===devices.length&&known?' condition-normal':'');
    return `<article class="parameter-card${style}"><h2 class="parameter-label">${icon(definition.icon)}${definition.label}</h2><div class="parameter-value"><strong>${count}</strong><span>${count===1?'site':'sites'} ${definition.problem}</span></div><p class="parameter-note">${key==='humidity'?'Display only · ':''}${known} reporting live · ${devices.length-known} unknown / offline</p></article>`;
  }).join('');
  $('alert-count').textContent=events.length;
  $('severity-summary').innerHTML=['CRITICAL','WARNING'].map(s=>`<span class="${s.toLowerCase()}"><strong>${events.filter(e=>e.severity===s).length}</strong> ${s.toLowerCase()}</span>`).join('');
  $('alert-list').innerHTML=events.length?events.slice(0,3).map(e=>eventMarkup(e)).join(''):empty('No unresolved alerts received',unknown.length?'Some sites have unknown conditions. This does not confirm that they are safe.':'Current site readings remain visible above.');
  const hiddenCritical=events.slice(3).filter(e=>e.severity==='CRITICAL').length;
  $('alert-coverage').textContent=`Top ${Math.min(3,events.length)} of ${events.length} alerts${hiddenCritical?` · ${hiddenCritical} more critical alerts`:''}`;
  $('all-alerts').textContent=`Review all ${events.length} alerts`;$('all-alerts').disabled=!events.length;
  renderFocus(sites.find(s=>s.id===state.focus),events);
  const otherSites=sites.filter(s=>s.id!==state.focus);
  const secondary=events.map(e=>otherSites.find(s=>s.id===e.siteId)).find(Boolean)
    ??otherSites.find(s=>s.enabled&&s.abnormal)
    ??otherSites.find(s=>s.enabled&&s.unknown)
    ??otherSites.find(s=>['Live','Partly live'].includes(siteConnectivity(s).label))
    ??otherSites.find(s=>s.enabled)??otherSites[0];
  renderFocus(secondary,events,'focus-secondary');
}
function renderFocus(site,events,prefix='focus') {
  const focusElement=suffix=>$(prefix+suffix);
  const selected=events.filter(e=>e.siteId===site?.id);
  const severity=selected.map(e=>e.severity).sort((a,b)=>rank[a]-rank[b])[0];
  focusElement('').classList.toggle('has-critical',selected.some(e=>e.severity==='CRITICAL'));
  focusElement('-heading').textContent=site?`${site.id} · ${site.name}`:prefix==='focus-secondary'?'No second room available':'No room selected';
  focusElement('-status').className=`status ${severity?severity.toLowerCase():site?.abnormal?'critical':site?.unknown?'unknown':''}`;
  focusElement('-status').textContent=severity?titleCase(severity):site?.pending?'No readings yet':site?siteCondition(site):'No selection';
  focusElement('-metrics').innerHTML=site?keys.map(key=>{
    const r=site.readings[key],severity=key==='humidity'?'display-only':!r.known||!r.classified?'unknown':r.abnormal?(r.severity??definitions[key].severity.toLowerCase()):r.confirming?'warning':'normal';
    return `<div class="metric"><p class="metric-label">${definitions[key].label}</p><div class="reading reading-${severity} ${!r.known||['smoke','power'].includes(key)?'word':''}">${focusReading(site,key)}</div><p class="metric-note">${esc(!r.known&&r.value!==undefined?'Last: '+readingText(site,key,true):ruleText(site,key))}</p></div>`;
  }).join(''):'';
  focusElement('-note').innerHTML=site?`<span class="cell-sub">${esc(site.id)} connection</span>${connectivityMarkup(site)} ${esc(selected[0]?`Unresolved alert from ${dateLabel(selected[0].event_time)}: ${selected[0].message}`:(site.pending?`No reports from ${site.id} yet.`:site.unknown?'Some readings or limits are missing.':'No unresolved alerts received.'))} <a class="text-link" href="#sites/${encodeURIComponent(site.id)}">Open site →</a>`:'Inspect an alert or open a site from Remote Sites.';
  focusElement('-freshness').textContent=site?`${site.data_source==='sample'?'Sample snapshot · ':'Last sensor observation: '}${dateLabel(site.observedAt)}${site.nodes.length>1?' · shows worst readings across nodes':''}`:'No sensor observations selected';
}
function paginate(target,rows,page,size,type) {
  const pages=Math.max(1,Math.ceil(rows.length/size));page=Math.max(1,Math.min(page,pages));state[type+'Page']=page;
  $(target).innerHTML=`<span>${rows.length?`${(page-1)*size+1}–${Math.min(page*size,rows.length)} of ${rows.length}`:'0'} ${type==='site'?'sites':'alerts'}</span><div class="pagination-actions"><button data-page-step="${type}" data-step="-1" ${page===1?'disabled':''}>Previous</button><span>Page ${page} of ${pages}</span><button data-page-step="${type}" data-step="1" ${page===pages?'disabled':''}>Next</button></div>`;
  return rows.slice((page-1)*size,page*size);
}
function renderQueue(events) {
  $('queue-stats').innerHTML=['CRITICAL','WARNING'].map(s=>stat(titleCase(s),events.filter(e=>e.severity===s).length,'Unresolved conditions')).join('')+stat('Needs acknowledgment',events.filter(e=>e.status==='ACTIVE').length,'Saved operator review');
  const query=$('alert-search').value.trim().toLowerCase();
  const filtered=events.filter(e=>`${e.siteId} ${e.node_id} ${e.message}`.toLowerCase().includes(query)&&($('alert-severity').value==='all'||e.severity.toLowerCase()===$('alert-severity').value.toLowerCase())&&($('alert-condition').value==='all'||e.key===$('alert-condition').value)&&($('alert-review').value==='all'||($('alert-review').value==='ack'?e.status==='ACKNOWLEDGED':e.status==='ACTIVE')));
  const rows=paginate('queue-pagination',filtered,state.alertPage,10,'alert');
  $('queue-results').innerHTML=table([['Severity / site','',e=>`${status(titleCase(e.severity),e.severity.toLowerCase())}<div class="cell-sub">${siteLink(e.siteId)}</div>`],['Condition','',e=>`<button class="text-button" data-record="${esc(e.id)}">${esc(e.alert_type.replaceAll('_',' '))}</button><p class="cell-sub">${esc(e.message)}</p>`],['Detected · CAT','',e=>esc(eventLabel(e))],['Review status','',e=>e.status==='ACKNOWLEDGED'?'Acknowledged':'Needs acknowledgment'],['Action','',e=>`<button data-ack="${esc(e.id)}" ${e.status==='ACKNOWLEDGED'?'disabled':''}>${e.status==='ACKNOWLEDGED'?'Acknowledged':'Acknowledge'}</button> <button data-clear-alert="${esc(e.id)}">Clear alert</button>`]],rows,events.length?'No alerts match the filters.':'No unresolved alerts have been received. Missing reports do not confirm safety.');
}
function renderSites(sites,events) {
  $('site-stats').innerHTML=stat('Total sites',sites.length,'Registered equipment rooms')+stat('Within limits',sites.filter(s=>s.enabled&&!s.unknown&&!s.abnormal).length,'Current readings and configured limits')+stat('Abnormal',sites.filter(s=>s.enabled&&s.abnormal).length,'Known environmental problems')+stat('Unknown / inactive',sites.filter(s=>s.unknown).length,'Incomplete readings, limits or deactivated');
  const query=$('site-search').value.trim().toLowerCase();
  const filtered=sites.filter(s=>`${s.id} ${s.name} ${s.region}`.toLowerCase().includes(query)&&($('site-region').value==='all'||s.region===$('site-region').value)&&($('site-condition').value==='all'||($('site-condition').value==='abnormal'?s.abnormal:$('site-condition').value==='unknown'?s.unknown:!s.unknown&&!s.abnormal)));
  const rows=paginate('site-pagination',filtered,state.sitePage,12,'site');
  $('site-results').innerHTML=table([['Site / region','',s=>`${siteLink(s.id)}<span class="cell-sub">${esc(s.name)} · ${esc(s.region)}</span>`],['Connection','',s=>connectivityMarkup(s)],['Condition','',s=>`${status(siteCondition(s),s.abnormal?'critical':s.unknown?'unknown':'normal')}<span class="cell-sub">${events.filter(e=>e.siteId===s.id).length} unresolved alerts</span>`],['Temperature','',s=>esc(readingText(s,'temperature'))],['Humidity','',s=>esc(readingText(s,'humidity'))],['Smoke / mains','',s=>`Smoke: ${esc(readingText(s,'smoke'))}<span class="cell-sub">Mains: ${esc(readingText(s,'power'))}</span>`],['Last observation','',s=>esc(dateLabel(s.observedAt))]],rows,'Register your first site or change the filters.');
}
function thresholdSync(site) {
  if(site.data_source==='sample')return '<p>Stored sample settings; no device delivery.</p>';
  if(!site.nodes.length)return '<p>No enabled monitoring nodes at this site.</p>';
  return site.nodes.map(n=>{
    const config=all('node_configuration').find(c=>c.node_id===n.node_id);
    const applied=config&&config.applied_revision===config.revision&&!config.last_error;
    const label=config?.last_error?'Device rejected settings':applied?'Applied on device':'Awaiting device acknowledgment';
    return `<p><span class="mono">${esc(n.node_id)}</span>${status(label,applied?'normal':'warning')}${config?.last_error?`<span>${esc(config.last_error)}</span>`:''}</p>`;
  }).join('');
}
function actuatorStatus(node,actuator) {
  const row=all('actuator_control').find(r=>r.node_id===node.node_id&&r.actuator===actuator);
  if(!row)return '<p class="workspace-note">Not reported</p>';
  const applied=row.applied_revision===row.revision&&!row.last_error;
  const recent=applied&&state.connected&&Date.now()-Date.parse(row.observed_at)<30000&&Date.now()-Date.parse(node.last_seen)<(state.data.node_offline_seconds??15)*1000;
  const expired=row.mode!=='AUTO'&&row.expires_at*1000<=Date.now();
  const awaitingExpiry=expired&&row.effective_mode!=='AUTO';
  const label=row.last_error?'Device rejected command':!applied?'Awaiting device acknowledgment':!recent?'Device report stale':awaitingExpiry?'Override expired · awaiting device report':'Confirmed by node';
  const reasons={expired:'Override expired; automatic control resumed.',temperature_safety:'Latched temperature alarm: cooling stays on until recovery is confirmed.',sensor_fault:'Temperature sensor fault: cooling stays on.',smoke_alarm:'Smoke detected: buzzer stays on.',clock_unavailable:'Waiting for device clock; automatic control active.',manual_override:'Five-minute manual override active; the alarm remains active.',smoke_silenced:'Buzzer silenced for five minutes; the smoke alarm remains latched.'};
  return `${status(label,recent&&!awaitingExpiry&&!row.last_error?'normal':'warning')}<p class="workspace-note">Requested: ${row.mode==='AUTO'?'Automatic':row.mode==='ON'?'On':'Off'}${row.mode!=='AUTO'?` · until ${esc(dateLabel(new Date(row.expires_at*1000).toISOString()))}`:''}</p>${row.reported_at?`<p>Node output: <strong>${recent&&!awaitingExpiry?(row.output_on?'On':'Off'):'Unknown'}</strong><span class="cell-sub">${esc(dateLabel(row.observed_at))}${row.effective_mode==='AUTO'?' · automatic':''}</span></p>`:''}${row.last_error?`<p class="form-error">${esc(row.last_error)}</p>`:recent&&reasons[row.override_reason]?`<p class="workspace-note">${esc(reasons[row.override_reason])}</p>`:''}`;
}
function actuatorControls(site) {
  if(site.data_source==='sample')return empty('Device controls unavailable','This site contains stored sample data.');
  if(!site.nodes.length)return empty('No monitoring nodes','Register and enable a monitoring node to control its actuators.');
  return `<div class="actuator-list">${site.nodes.map(n=>['fan','buzzer'].map(a=>`<article class="actuator-row"><div><h4>${a==='fan'?'Cooling fan':'Alarm buzzer'}${site.nodes.length>1?` <span class="cell-sub mono">${esc(n.node_id)}</span>`:''}</h4><div id="actuator-status-${esc(n.node_id)}-${a}" role="status">${actuatorStatus(n,a)}</div></div><div class="actuator-modes" role="group" aria-label="${a==='fan'?'Fan':'Buzzer'} mode${site.nodes.length>1?' for '+esc(n.node_id):''}">${[['AUTO','Auto'],['ON','On'],['OFF','Off']].map(([mode,label])=>`<button type="button" data-actuator="${a}" data-node="${esc(n.node_id)}" data-mode="${mode}" ${!state.connected||!site.enabled?'disabled':''}>${a==='buzzer'&&mode==='OFF'?'Silence (5 min)':label}</button>`).join('')}</div></article>`).join('')).join('')}</div><p id="actuator-feedback" class="workspace-note" role="status"></p>`;
}
function temperatureSettings(siteId,value) {
  const limits=all('site_settings').find(s=>s.site_id===siteId);
  if(!limits)throw new Error('Site settings unavailable. Refresh before saving.');
  const temperature=String(value??'').trim()===''?NaN:Number(value);
  if(!Number.isFinite(temperature)||temperature < -40||temperature > 80)throw new Error('Use a temperature from −40 to 80 °C.');
  // The existing API/device contract retains humidity fields; users edit temperature only.
  return {temperature,humidity_low:limits.humidity_low,humidity_high:limits.humidity_high};
}
function siteManagement(site) {
  const limits=site.limits;
  return panel('Manage site','Thresholds & actuators',`<div class="site-management-body"><div class="site-management-columns"><section class="management-thresholds" aria-labelledby="threshold-section-title"><h3 id="threshold-section-title">Temperature threshold</h3><form id="threshold-form" class="management-form site-threshold-form"><label>Temperature max (°C)<input name="temperature" type="number" min="-40" max="80" step="0.1" required value="${limits?.temperature??''}"></label><div class="threshold-save"><button type="submit">Save temperature limit</button><p id="threshold-feedback" role="status" class="workspace-note">${limits?'':'Set room limits'}</p></div></form><div id="threshold-sync" class="threshold-sync" role="status" aria-label="Device threshold synchronization">${thresholdSync(site)}</div></section><section class="management-actuators" aria-labelledby="actuator-section-title"><h3 id="actuator-section-title">Actuators</h3><p class="workspace-note actuator-hint">Manual overrides last 5 minutes and do not clear alerts.</p>${actuatorControls(site)}</section></div><details class="management-help"><summary>Limits & control details</summary><p>Humidity is display-only and does not affect alerts or site condition. Default temperature: 27 °C max. Sources: <a class="text-link" href="https://handbook.ashrae.org/Handbooks/A23/SI/A23_Ch20/a23_ch20_si.aspx" target="_blank" rel="noopener noreferrer">ASHRAE</a> · <a class="text-link" href="https://www.dell.com/support/manuals/en-us/data-domain-3300/dd_p_7.2_7.6_spec_guide/air-quality-requirements?guid=guid-8767eb07-eb35-444e-ab87-75b8c3cab755&amp;lang=en-us" target="_blank" rel="noopener noreferrer">Dell</a>. Adjust for your equipment.</p><p>Automatic cooling follows the temperature alarm. Manual On/Off lasts five minutes, then returns to Auto. A smoke alarm stays latched until manual clear; buzzer silence does not clear it. Reports confirm commanded output, not physical operation. Remote controls require updated firmware.</p></details></div>`,`<div class="record-actions"><button data-edit-site="${esc(site.id)}">Edit details</button><button data-site-enabled="${site.enabled?0:1}" data-id="${esc(site.id)}">${site.enabled?'Deactivate':'Reactivate'}</button></div>`);
}
async function controlActuator(node,actuator,mode) {
  await api(`nodes/${encodeURIComponent(node)}/actuators/${actuator}`,'POST',{mode});
  await refresh(true);
  $('actuator-feedback').textContent=`${actuator==='fan'?'Fan':'Buzzer'} request saved. Awaiting device acknowledgment.`;
}
function temperatureDiagnostics(site) {
  const reports=site.nodes.map(n=>all('temperature_state').find(t=>t.node_id===n.node_id)).filter(Boolean);
  const disclosure=body=>`<details id="temperature-diagnostics" class="temperature-diagnostics"><summary>Temperature diagnostics</summary><div class="temperature-diagnostics-body">${body}</div></details>`;
  if(!reports.length)return disclosure(empty('No algorithm report','Updated firmware must report median filtering and alarm state.'));
  const labels={NORMAL:'Normal',WARMUP:'Collecting five valid samples',PENDING:'Pending temperature confirmation',ALARM:'Confirmed high-temperature alarm',RECOVERING:'Cooling — recovery warning',SENSOR_FAULT:'Sensor fault'};
  return disclosure('<p class="section-note">DHT22 · median of 5 · continuous confirmation · hysteresis</p>'+reports.map(t=>details([
    ['Node',t.node_id],['Observation',dateLabel(t.event_time)+(fresh(t)?'':' · Last known / offline')],
    ['Measured temperature',t.raw_c===null?'Invalid / unavailable':`${t.raw_c.toFixed(1)} °C`],
    ['Filtered temperature',t.filtered_c===null?'Unavailable':`${t.filtered_c.toFixed(1)} °C`],
    ['Temperature status',labels[t.status]],['Overheating alarm',t.active?'Active':'Inactive'],
    ['Severity',t.severity],['Fan commanded output',t.fan_on?'On':'Off'],
    ['Latest temperature alarm',t.last_alarm_epoch?dateLabel(new Date(t.last_alarm_epoch*1000).toISOString()):dateLabel(all('alert').filter(a=>a.node_id===t.node_id&&a.alert_type==='HIGH_TEMPERATURE').map(a=>a.event_time).sort().at(-1))]
  ])).join(''));
}
function renderSite(site,background=false) {
  if(!site){$('site-page').innerHTML=`<a href="#sites" class="text-link">← All remote sites</a>${empty('Site not found','Return to the inventory or refresh the dashboard.')}`;return;}
  const events=alerts().filter(e=>e.siteId===site.id),limits=site.limits;
  const connection=siteConnectivity(site);
  const missing=conditionKeys.filter(k=>!site.readings[k].known).map(k=>definitions[k].label.toLowerCase());
  const conditionLabel=site.enabled&&!site.abnormal&&!limits&&!missing.length?'Limits not set':siteCondition(site);
  const gaps=[...(site.readings.temperature.confirming?['Temperature is undergoing confirmation']:[]),...(!limits?['Temperature limit is not set']:[]),...(missing.length?['Current '+missing.join(', ')+' status is unavailable']:[])];
  const html=`<div id="site-live-summary"><a href="#sites" class="text-link site-back">← All remote sites</a>
    <section class="site-overview" aria-label="Site overview">
      <div class="site-overview-main"><div class="site-overview-heading"><div><h2>${esc(site.id)} · ${esc(site.name)}</h2><p class="site-location">${esc(site.location||'Location not specified')}${site.region&&site.region!=='Unassigned'?' · '+esc(site.region):''}</p></div></div>
      <dl class="site-overview-facts"><div><dt>Connection</dt><dd title="${esc(connection.note)}">${status(connection.label,connection.type)}</dd></div><div><dt>Latest observation</dt><dd>${site.pending?'Awaiting first report':esc(dateLabel(site.observedAt))}</dd></div><div><dt>Active alerts</dt><dd>${events.length} unresolved</dd></div><div><dt>Condition</dt><dd>${status(conditionLabel,site.abnormal?'critical':site.unknown?'unknown':'normal')}</dd></div></dl></div>
      ${site.pending||site.unknown?`<div class="site-data-note">${icon('info')}<p>${site.pending?'Awaiting the first sensor report.':esc(gaps.join('. '))+'.'}${!limits?' Set limits in Manage site below.':''}</p></div>`:''}
    </section>
    <div class="parameter-grid">${keys.map(k=>`<article class="parameter-card"><h3 class="parameter-label">${icon(definitions[k].icon)}${definitions[k].label}</h3><div class="site-reading mono">${esc(readingText(site,k))}</div><p class="parameter-note">${esc(!site.readings[k].known?'Last known: '+readingText(site,k,true):ruleText(site,k))}</p></article>`).join('')}</div>
    ${temperatureDiagnostics(site)}</div>${siteManagement(site)}

    <div id="site-live-details" class="site-detail-grid">${siteEventsPanel(site,events)}</div>`;
  if(background&&$('site-live-summary')&&$('site-live-details')){
    // Only replace telemetry sections; leave threshold inputs and focus untouched.
    const diagnosticsOpen=$('temperature-diagnostics')?.open??false;
    const template=document.createElement('template');template.innerHTML=html;
    for(const id of ['site-live-summary','site-live-details'])$(id).innerHTML=template.content.querySelector('#'+id).innerHTML;
    if($('temperature-diagnostics'))$('temperature-diagnostics').open=diagnosticsOpen;
    if($('threshold-sync'))$('threshold-sync').innerHTML=thresholdSync(site);
    for(const node of site.nodes)for(const actuator of ['fan','buzzer']){
      const target=$(`actuator-status-${node.node_id}-${actuator}`);
      if(target)target.innerHTML=actuatorStatus(node,actuator);
    }
  }else $('site-page').innerHTML=html;
}
function siteEventView(siteId) {
  if(state.siteEvents?.siteId!==siteId)state.siteEvents={siteId,filter:'all',page:1};
  return state.siteEvents;
}
function siteEventRows(site) {
  const belongs=row=>site.nodes.some(n=>n.node_id===row.node_id);
  const rows=[];
  for(const a of all('alert').filter(a=>belongs(a)&&parameterKey(a.alert_type)!=='humidity')){
    rows.push({...a,type:'alerts',title:a.alert_type.replaceAll('_',' '),description:a.message,label:dateLabel(a.event_time),at:a.event_time,stage:'detected'});
    if(a.status==='RESOLVED'&&a.resolved_at){
      const next=a.resolution_source!=='manual'&&a.alert_type==='HIGH_TEMPERATURE'&&all('alert').find(b=>b.alert_id!==a.alert_id&&b.node_id===a.node_id&&b.alert_type===a.alert_type&&b.event_time===a.resolved_at&&b.severity!==a.severity);
      rows.push({...a,type:'alerts',transition_severity:next?.severity,title:a.resolution_source==='manual'?'Alert manually cleared':next?`Severity changed to ${titleCase(next.severity)}`:'Alert recovered',description:a.message+(a.clearance_reason?' · Reason: '+a.clearance_reason:''),label:dateLabel(a.resolved_at),at:a.resolved_at,stage:'closed'});
    }
  }
  for(const a of all('actuator_event').filter(belongs))rows.push({...a,type:'actuation',title:`${a.actuator_type} · ${a.action}`,description:a.reason||'Device-reported action',label:dateLabel(a.event_time),at:a.event_time});
  for(const a of all('link_event').filter(belongs))rows.push({...a,type:'connectivity',title:a.event_type.replaceAll('_',' '),description:a.details||'Device-reported link transition',label:dateLabel(a.event_time),at:a.event_time});
  for(const row of rows){
    if(row.clock_quality==='unknown'&&row.stage!=='closed'){
      row.at=row.received_at;row.label=`UTC unknown · uptime ${row.event_uptime_ms??'unknown'} ms · Received ${dateLabel(row.received_at)}`;
    }
  }
  return rows.sort((a,b)=>(Date.parse(b.at)||0)-(Date.parse(a.at)||0));
}
function siteEventsPanel(site,active) {
  const view=siteEventView(site.id),rows=siteEventRows(site);
  const filtered=rows.filter(r=>view.filter==='all'||r.type===view.filter),size=20,pages=Math.max(1,Math.ceil(filtered.length/size));
  view.page=Math.min(view.page,pages);
  const shown=filtered.slice((view.page-1)*size,view.page*size);
  const activeMarkup=active.length?`<div class="site-alerts">${active.map(e=>`<article class="site-alert"><div class="site-alert-heading">${status(titleCase(e.severity),e.severity.toLowerCase())}<button class="text-button" data-record="${esc(e.id)}">${esc(titleCase(e.alert_type.replaceAll('_',' ')))}</button>${status(e.status==='ACKNOWLEDGED'?'Acknowledged':'Needs acknowledgment')}<button data-ack="${esc(e.id)}" ${e.status==='ACKNOWLEDGED'?'disabled':''}>${e.status==='ACKNOWLEDGED'?'Acknowledged':'Acknowledge'}</button><button data-clear-alert="${esc(e.id)}">Clear alert</button></div><p>${esc(e.message)}</p>${smokeResetNote(e)?`<p class="section-note">${esc(smokeResetNote(e))}</p>`:''}<p>${esc(e.node_id)} · ${esc(eventLabel(e))}</p></article>`).join('')}</div>`:`<p class="section-note">No unresolved alerts. Unknown readings do not confirm safe conditions.</p>`;
  const timeline=shown.length?`<ol class="site-event-timeline">${shown.map(e=>`<li><div class="site-event-marker">${icon(e.type==='alerts'?'warning':e.type==='actuation'?'settings':'wifi')}</div><article><div class="site-event-meta">${status({alerts:'Alert',actuation:'Actuation',connectivity:'Connectivity'}[e.type])}${e.type==='alerts'?status(e.stage==='closed'?(e.resolution_source==='manual'?'Manually cleared':e.transition_severity?`Changed to ${titleCase(e.transition_severity)}`:'Recovered'):titleCase(e.severity),e.stage==='closed'?'':e.severity.toLowerCase()):''}${e.simulated?status('Simulated','warning'):''}<span>${esc(e.node_id)}</span><span>${esc(e.label)}</span></div><h4>${esc(titleCase(e.title))}</h4><p>${esc(e.description)}</p>${e.trigger_alert_id?`<p class="cell-sub">Trigger alert: ${esc(e.trigger_alert_id)}</p>`:''}</article></li>`).join('')}</ol>`:empty('No matching events','No stored events match this filter for this site.');
  return panel('Site events','Alerts, device-reported actions and link transitions · CAT',`<section aria-labelledby="site-active-title"><h3 class="site-events-heading" id="site-active-title">Active alerts · ${active.length}</h3><p class="section-note">Always visible across filters. Acknowledgment does not clear a hazard.</p>${activeMarkup}</section><section aria-labelledby="site-timeline-title"><div class="site-events-toolbar"><h3 id="site-timeline-title">Event timeline</h3><div class="site-event-filters" role="group" aria-label="Filter site events">${[['all','All'],['alerts','Alerts'],['actuation','Actuation'],['connectivity','Connectivity']].map(([key,label])=>`<button type="button" data-site-event-filter="${key}" aria-pressed="${view.filter===key}">${label}</button>`).join('')}</div></div><p class="section-note">Newest first · UTC-unknown events use receipt time. Stored history may be limited; actions do not confirm physical operation.</p>${timeline}<div class="panel-footer"><span>${filtered.length?`${(view.page-1)*size+1}–${Math.min(view.page*size,filtered.length)} of ${filtered.length}`:'0'} events</span><div class="pagination-actions"><button data-site-event-step="-1" ${view.page===1?'disabled':''}>Previous</button><span>Page ${view.page} of ${pages}</span><button data-site-event-step="1" ${view.page===pages?'disabled':''}>Next</button></div></div></section>`);
}
function renderRecord() {
  const event=alerts().find(e=>e.id===state.recordId);if(!event){$('record-detail').close();return;}
  $('record-title').textContent=event.alert_type.replaceAll('_',' ');
  $('record-body').innerHTML=`<div class="record-summary">${status(titleCase(event.severity),event.severity.toLowerCase())}${siteLink(event.siteId)}</div><p class="record-description">${esc(event.message)}</p>${details([['Node',event.node_id],['Sensor',event.sensor_id||'Node-level alert'],['Condition state','Unresolved'],['Operator review',event.status],['Detected',eventLabel(event)],['Source',event.simulated?'SIMULATED event':'Device event'],['Received at NOC',dateLabel(event.received_at)],['Acknowledged',dateLabel(event.acknowledged_at)],['Delivery priority',event.priority],['Delivery delay',event.clock_quality==='unknown'?'Unknown (device UTC unavailable)':((Date.parse(event.received_at)-Date.parse(event.event_time))/1000).toFixed(2)+' s']])}<p class="section-note">Acknowledgment records review. Clear an outdated alert manually with a reason; device recovery is recorded separately.</p><div class="record-actions"><a class="button-link" href="#sites/${encodeURIComponent(event.siteId)}">Open site details</a><button data-ack="${esc(event.id)}" ${event.status==='ACKNOWLEDGED'?'disabled':''}>${event.status==='ACKNOWLEDGED'?'Acknowledged':'Acknowledge alert'}</button><button data-clear-alert="${esc(event.id)}">Clear alert</button></div>`;
}
function renderAlertDialog() {$('detail-title').textContent=`Active alerts (${alerts().length})`;$('detail-body').innerHTML=alerts().map(e=>eventMarkup(e,true)).join('');}
function renderExtension() {
  let html='';
  if(state.page==='evaluation'){
    html=panel('Bandwidth by aggregation strategy','All saved delivery records. JSON payload bytes exclude transport headers.',table([['Node','node_id'],['Strategy','aggregation_method'],['Messages','messages'],['Payload bytes','payload_bytes']],all('bandwidth')));
    html+=panel('Message delivery evidence','Latest 500 deliveries; retries with the same logical ID count once.',table([['Message','message_id'],['Node','node_id'],['Type','message_type'],['Priority','priority'],['QoS','qos'],['Strategy','aggregation_method'],['Payload bytes','payload_bytes'],['Replayed','',r=>r.replayed?'Yes':'No'],['Delay (s)','',r=>r.clock_skew_ms?`Clock ahead ${r.clock_skew_ms} ms`:((Date.parse(r.received_at)-Date.parse(r.event_time))/1000).toFixed(2)]],all('message_delivery')));
    html+=panel('Alarm validation evidence','Latest 500 recorded decisions, including historical sample methods. Current room firmware uses single-sensor temporal validation and does not publish these evaluation records. Ground-truth labels are needed to measure false positives.',table([['Node','node_id'],['Parameter','parameter'],['Decision','decision'],['Primary','primary_value'],['Historical comparison','validation_value'],['Decision (s)','',r=>((Date.parse(r.decided_at)-Date.parse(r.started_at))/1000).toFixed(2)],['Alert','alert_id'],['Reason','reason']],all('alarm_evaluation')));
  }
  if(state.page==='trends'){
    html=panel('Environmental sensor trends','Stored sensor values by original event time; sample history uses its fixed snapshot.',`<form id="history-form" class="filters"><label>Site<select name="site_id" id="history-site"><option value="all">All sites</option>${all('site').map(s=>`<option value="${esc(s.site_id)}">${esc(s.site_name)}</option>`).join('')}</select></label><label>Sensor<select name="sensor_id" id="history-sensor" required>${sensorOptions()}</select></label><label>Time range<select name="hours"><option value="1">Last hour</option><option value="24" selected>Last 24 hours</option><option value="168">Last 7 days</option></select></label><label>Aggregation<select name="method"><option>raw</option><option>60s</option><option>300s</option></select></label><button type="submit" ${all('sensor').length?'':'disabled'}>Load trends</button></form><p class="section-note">${state.data?.pending_telemetry??0} readings awaiting historical storage${state.data?.influx_configured?'':' · InfluxDB is not configured'}.</p><div id="history-results" aria-live="polite">${state.history||empty('Choose a sensor','Load recorded readings for the selected period. Sample sites load their saved demonstration readings.')}</div>`);
  }
  $('extension-page').innerHTML=html;
}
function sensorOptions(site='all') {return all('sensor').filter(s=>site==='all'||all('node').some(n=>n.node_id===s.node_id&&n.site_id===site)).map(s=>`<option value="${esc(s.sensor_id)}">${esc(s.sensor_id)} · ${esc(s.sensor_type)} (${esc(s.unit)})</option>`).join('');}
function historyMarkup(rows,sensor,metadata={}) {
  if(!rows.length)return empty('No readings in this period','Try a different sensor, period or aggregation method.');
  const points=rows.map(r=>({x:Date.parse(r._time),y:Number(r.value??r.avg_value)})).filter(p=>Number.isFinite(p.x)&&Number.isFinite(p.y)).sort((a,b)=>a.x-b.x);
  let chart='';
  if(points.length>1){const min=Math.min(...points.map(p=>p.y)),max=Math.max(...points.map(p=>p.y)),start=points[0].x,end=points.at(-1).x;const path=points.map(p=>`${60+720*(p.x-start)/(end-start||1)},${170-135*(p.y-min)/(max-min||1)}`).join(' ');chart=`<svg class="live-history-chart" viewBox="0 0 820 220" role="img" aria-label="${esc(sensor?.unit)} observations; exact values in the table below"><line x1="60" x2="780" y1="170" y2="170" stroke="#d1d5db"/><polyline points="${path}" fill="none" stroke="#0369a1" stroke-width="2"/><text x="4" y="35">${esc(max.toFixed(1))}</text><text x="4" y="173">${esc(min.toFixed(1))}</text><text x="60" y="205">${esc(dateLabel(new Date(start).toISOString()))}</text><text x="780" y="205" text-anchor="end">${esc(dateLabel(new Date(end).toISOString()))}</text></svg>`;}
  return (metadata.source==='sample'?`<p class="section-note">Stored sample readings ? snapshot ${esc(dateLabel(metadata.reference_at))} ? not live telemetry</p>`:'')+chart+`<p class="section-note">${esc(sensor?.sensor_id)} · ${rows.length} newest readings · ${esc(sensor?.unit)} · maximum 1,000 points</p>`+table([['Observed','',r=>esc(dateLabel(r._time))],['Value','value'],['Minimum','min_value'],['Average','avg_value'],['Maximum','max_value'],['Samples','sample_count'],['Window (s)','window_seconds']],rows);
}
function route(moveFocus=true) {
  let hash=location.hash.slice(1)||'dashboard';if(hash==='main')return;
  if(['events','devices'].includes(hash)){location.hash='sites';hash='sites';}
  state.page=hash.startsWith('sites/')?'site':['dashboard','alerts','sites','evaluation','trends'].includes(hash)?hash:'dashboard';
  try{state.siteId=state.page==='site'?decodeURIComponent(hash.slice(6)):null;}catch{state.siteId=null;}
  state.historyRequest++;
  state.history=null;state.dirty=false;
  ['overview','alerts','sites','site'].forEach(name=>$(name+'-page').hidden=(name==='overview'?'dashboard':name)!==state.page);
  $('extension-page').hidden=!['evaluation','trends'].includes(state.page);
  document.body.classList.toggle('workspace-active',state.page!=='dashboard');
  const title={dashboard:'Environmental Monitoring System',alerts:'Alerts',sites:'Remote Sites',site:'Remote Sites',trends:'Trends',evaluation:'Evaluation'}[state.page];
  document.querySelector('h1').textContent=title;document.title=`${title} · EMS`;
  document.querySelectorAll('[data-page]').forEach(link=>{const selected=link.dataset.page===(state.page==='site'?'sites':state.page);link.classList.toggle('selected',selected);if(selected)link.setAttribute('aria-current','page');else link.removeAttribute('aria-current');});
  ['record-detail','site-editor','remove-site-dialog','detail'].forEach(id=>{if($(id).open)$(id).close();});
  render();if(moveFocus){$('main').focus();window.scrollTo(0,0);}
}
function openSite(id=null) {
  const row=id?all('site').find(s=>s.site_id===id):null;state.editor={kind:'site',id};
  $('site-editor-title').textContent=id?'Edit remote site':'Add remote site';
  document.querySelector('#create-site-form button[type="submit"]').textContent=id?'Save site details':'Add site';
  $('new-site-id').disabled=!!id;$('new-site-id').value=id||'';$('new-site-name').value=row?.site_name||'';$('new-site-region').value=row?.region||'';
  $('create-site-error').textContent='';$('site-editor').showModal();
}
async function acknowledge(id) {
  await api(`alerts/${encodeURIComponent(id)}/acknowledge`,'POST',{});await refresh();
  $('announcement').textContent='Acknowledgment saved. The hazard remains unresolved.';
}
function openClearAlert(id) {
  const event=all('alert').find(a=>a.alert_id===id&&a.status!=='RESOLVED');
  if(!event)return;
  state.clearId=id;
  const smoke=event.alert_type==='SMOKE';
  $('clear-alert-title').textContent=smoke?'Clear smoke alarm?':'Clear alert?';
  $('clear-alert-explanation').textContent=smoke?'Request a device-confirmed reset of the latched smoke alarm and stop its buzzer. The MQ-2 must be warmed up and confirm safe readings. Buzzer silence alone does not clear the alert.':'Remove this alert from the active list and keep it in history as manually cleared. This does not confirm recovery or stop local temperature controls.';
  $('confirm-clear-alert').textContent=smoke?'Clear smoke alarm & stop buzzer':'Clear alert';
  $('clear-alert-description').textContent=`${titleCase(event.alert_type.replaceAll('_',' '))} · ${event.node_id} · detected ${eventLabel(event)}`;
  $('clear-alert-reason').value='';$('clear-alert-error').textContent='';
  $('clear-alert-dialog').showModal();$('clear-alert-reason').focus();
}
function initialize() {
  document.body.classList.add('connected-dashboard');
  document.querySelector('.header-actions').innerHTML='<span id="sample-badge" class="badge" hidden></span><span id="connection-badge" class="badge">Connecting…</span><button id="refresh-data" type="button">Refresh</button>';
  const notice=document.createElement('p');notice.id='data-notice';notice.className='notice';notice.hidden=true;notice.setAttribute('role','status');document.querySelector('.page-header').after(notice);
  document.querySelector('.page-footer').innerHTML='<span>Stored sensor observations · CAT (UTC+02:00)</span><span>Unconfigured and stale readings remain unknown · updates automatically every 2 seconds</span>';
  document.querySelector('#sites-page .panel-header p').textContent='Select a site to view its readings, equipment and saved settings.';
  document.querySelector('#sites-page > .workspace-note').textContent='Each condition count requires fresh sensor coverage. A site with a known hazard can still have other missing readings. Battery and current readings describe the monitoring node.';
  document.querySelector('#site-editor .dialog-header p').textContent='Site details are saved to the server.';
  document.querySelector('#site-editor .workspace-note').textContent='New sites start with unknown conditions until their monitoring nodes report.';
  document.querySelector('#detail .dialog-header p').textContent='Stored events · acknowledgment does not resolve a hazard';
  $('new-site-id').pattern='[A-Za-z0-9_-]{1,80}';$('new-site-id').maxLength=80;
  $('new-site-region').insertAdjacentHTML('afterbegin','<option value="">Unassigned</option>');
  $('remove-site-title').textContent='Deactivate site?';$('confirm-remove-site').textContent='Deactivate site';
  document.querySelector('#remove-site-dialog .workspace-note').textContent='Historical readings and unresolved alerts are retained. Incoming messages are rejected until the site is reactivated.';
  $('refresh-data').addEventListener('click',()=>refresh());
  $('add-site').addEventListener('click',()=>openSite());
  $('close-record').addEventListener('click',()=>$('record-detail').close());
  $('close-detail').addEventListener('click',()=>$('detail').close());
  $('all-alerts').addEventListener('click',()=>{renderAlertDialog();$('detail').showModal();});
  for(const kind of ['alert','site']){
    $(kind+'-filters').addEventListener('submit',e=>e.preventDefault());
    for(const event of ['input','change','reset'])$(kind+'-filters').addEventListener(event,()=>queueMicrotask(()=>{state[kind+'Page']=1;render();}));
  }
  $('create-site-form').addEventListener('submit',async event=>{
    event.preventDefault();const button=event.submitter;button.disabled=true;
    try{const body={site_name:$('new-site-name').value.trim(),region:$('new-site-region').value||null};const id=state.editor.id;if(!id)body.site_id=$('new-site-id').value.trim();await api('records/site'+(id?'/'+id:''),id?'PATCH':'POST',body);$('site-editor').close();await refresh();location.hash='sites/'+encodeURIComponent(id||body.site_id);}
    catch(error){$('create-site-error').textContent=error.message;}finally{button.disabled=false;}
  });
  $('clear-alert-form').addEventListener('submit',async event=>{
    event.preventDefault();const button=event.submitter;button.disabled=true;
    try{
      const result=await api(`alerts/${encodeURIComponent(state.clearId)}/clear`,'POST',{reason:$('clear-alert-reason').value.trim()});
      $('clear-alert-dialog').close();await refresh();
      $('announcement').textContent=result.clear_pending?'Smoke reset requested. The alarm remains active until the node confirms clearance.':'Alert manually cleared. Its history and reason have been saved.';
    }catch(error){$('clear-alert-error').textContent=error.message;}finally{button.disabled=false;}
  });
  $('site-page').addEventListener('submit',async event=>{
    if(event.target.id!=='threshold-form')return;event.preventDefault();event.submitter.disabled=true;
    try{const body=temperatureSettings(state.siteId,new FormData(event.target).get('temperature'));await api(`sites/${state.siteId}/settings`,'POST',body);state.dirty=false;await refresh();$('threshold-feedback').textContent='Thresholds saved; awaiting device acknowledgment. Existing alerts need a recovery event or manual clearance.';}
    catch(error){$('threshold-feedback').textContent=error.message;event.submitter.disabled=false;}
  });
  $('site-page').addEventListener('input',event=>{if(event.target.closest('#threshold-form'))state.dirty=true;});
  $('confirm-remove-site').addEventListener('click',async()=>{
    try{await api(`records/site/${state.deactivateId}`,'PATCH',{enabled:0});$('remove-site-dialog').close();await refresh();}
    catch(error){$('remove-site-description').textContent=error.message;}
  });
  document.addEventListener('click',async event=>{
    const button=event.target.closest('button');const link=event.target.closest('a');
    if(link&&$('record-detail').open)$('record-detail').close();
    if(!button)return;
    try{
      if(button.dataset.siteEventFilter||button.dataset.siteEventStep){
        const view=siteEventView(state.siteId);
        if(button.dataset.siteEventFilter){view.filter=button.dataset.siteEventFilter;view.page=1;}
        else view.page=Math.max(1,view.page+Number(button.dataset.siteEventStep));
        $('site-live-details').innerHTML=siteEventsPanel(fleet().find(s=>s.id===state.siteId),alerts().filter(e=>e.siteId===state.siteId));
        const selector=button.dataset.siteEventFilter?`[data-site-event-filter="${view.filter}"]`:`[data-site-event-step="${button.dataset.siteEventStep}"]:not(:disabled)`;
        $('site-live-details').querySelector(selector)?.focus();
      }
      if(button.dataset.closeManagement)$(button.dataset.closeManagement).close();
      if(button.dataset.ack){button.disabled=true;await acknowledge(button.dataset.ack);}
      if(button.dataset.clearAlert)openClearAlert(button.dataset.clearAlert);
      if(button.dataset.actuator){
        button.disabled=true;
        try{await controlActuator(button.dataset.node,button.dataset.actuator,button.dataset.mode);}
        finally{button.disabled=!state.connected;}
      }
      if(button.dataset.record){state.recordId=button.dataset.record;renderRecord();$('record-detail').showModal();}
      if(button.dataset.focus){state.focus=button.dataset.focus;state.focusManual=true;$('detail').close();if(state.page!=='dashboard')location.hash='dashboard';else render();$('focus').focus();}
      if(button.dataset.pageStep){const kind=button.dataset.pageStep;state[kind+'Page']+=Number(button.dataset.step);render();$(kind==='alert'?'queue-results':'site-results').scrollIntoView({block:'start'});}
      if(button.dataset.editSite)openSite(button.dataset.editSite);
      if(button.hasAttribute('data-site-enabled')){
        if(button.dataset.siteEnabled==='0'){state.deactivateId=button.dataset.id;$('remove-site-description').textContent=`Deactivate ${button.dataset.id}? Historical records and unresolved alerts remain visible.`;$('remove-site-dialog').showModal();}
        else {await api(`records/site/${button.dataset.id}`,'PATCH',{enabled:1});await refresh();}
      }
    }catch(error){button.disabled=false;$('data-notice').hidden=false;$('data-notice').textContent=error.message;}
  });
  $('extension-page').addEventListener('change',event=>{if(event.target.closest('#history-form')){if(event.target.id==='history-site')$('history-sensor').innerHTML=sensorOptions(event.target.value);state.historyRequest++;state.history=null;$('history-results').innerHTML=empty('Load the selected readings','Use Load trends to apply these filters.');}});
  $('extension-page').addEventListener('submit',async event=>{
    if(event.target.id!=='history-form')return;event.preventDefault();const version=++state.historyRequest;const params=new URLSearchParams(new FormData(event.target));$('history-results').textContent='Loading stored readings…';
    try{const result=await api('history?'+params);if(version!==state.historyRequest||state.page!=='trends')return;state.history=historyMarkup(result.rows,all('sensor').find(s=>s.sensor_id===params.get('sensor_id')),result);$('history-results').innerHTML=state.history;}
    catch(error){if(version===state.historyRequest&&$('history-results'))$('history-results').innerHTML=empty('Historical readings unavailable',error.message);}
  });
  const mobile=window.matchMedia('(max-width: 759px)');let sidebarOpen=!mobile.matches;
  function sidebar(open,focus=false){sidebarOpen=open;$('sidebar').hidden=!open;document.body.classList.toggle('sidebar-collapsed',!open);document.body.classList.toggle('sidebar-open',open);$('sidebar-backdrop').hidden=!(open&&mobile.matches);$('main').inert=open&&mobile.matches;$('sidebar-toggle').setAttribute('aria-expanded',String(open));$('sidebar-toggle').setAttribute('aria-label',open?'Close sidebar':'Open sidebar');$('sidebar-toggle-icon').textContent=open?'menu_open':'menu';if(focus)(open&&mobile.matches?$('sidebar-close'):$('sidebar-toggle')).focus();}
  $('sidebar-toggle').addEventListener('click',()=>sidebar(!sidebarOpen,true));$('sidebar-close').addEventListener('click',()=>sidebar(false,true));$('sidebar-backdrop').addEventListener('click',()=>sidebar(false,true));
  $('sidebar').addEventListener('click',event=>{if(mobile.matches&&event.target.closest('a'))sidebar(false,true);});
  document.addEventListener('keydown',event=>{if(event.key==='Escape'&&sidebarOpen&&!document.querySelector('dialog[open]'))sidebar(false,true);});
  mobile.addEventListener('change',()=>sidebar(!mobile.matches));sidebar(sidebarOpen);
  window.addEventListener('hashchange',()=>route());
  route(false);refresh();
  setInterval(()=>{if(!document.hidden)refresh(true);},2000);
  document.addEventListener('visibilitychange',()=>{if(!document.hidden)refresh(true);});
}
initialize();
