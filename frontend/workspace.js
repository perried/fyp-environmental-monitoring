'use strict';
// UI-only extensions of the overview fixtures. No network or device commands.
const workspace = { page: 'dashboard', siteId: null, alertPage: 1, sitePage: 1, recordId: null };
const escapeHtml = value => String(value).replace(/[&<>"']/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const regionFor = site => site.region ?? ['Southern','Central','Northern'][(site.number - 1) % 3];
const conditionFor = site => site.unknown ? 'unknown' : Object.keys(definitions).some(key => abnormal(site,key)) ? 'abnormal' : 'normal';
const conditionLabel = { unknown:'Unknown / stale', abnormal:'Abnormal', normal:'Within limits' };
const statCard = (label, value, note, urgent = false) => `<article class="parameter-card${urgent?' urgent':''}"><h3 class="parameter-label">${label}</h3><div class="parameter-value"><strong>${value}</strong></div><p class="parameter-note">${note}</p></article>`;
const statusChip = (label, style = '') => `<span class="status ${style}">${label}</span>`;
const siteLink = siteId => `<a class="text-link mono" href="#sites/${siteId}">${siteId}</a>`;
const emptyResults = (title, note) => `<div class="empty-state">${icon('search_off')}<h3>${title}</h3><p>${note}</p></div>`;

function filteredAlerts() {
  const query = $('alert-search').value.trim().toLowerCase();
  return activeAlerts().filter(event => {
    const ack = state.acknowledged.has(event.id);
    return `${event.siteId} ${event.title} ${event.description}`.toLowerCase().includes(query)
      && ($('alert-severity').value === 'all' || event.severity === $('alert-severity').value)
      && ($('alert-condition').value === 'all' || event.key === $('alert-condition').value)
      && ($('alert-review').value === 'all' || ($('alert-review').value === 'ack' ? ack : !ack));
  });
}
function pagination(target, total, page, size, kind) {
  const pages = Math.max(1, Math.ceil(total / size));
  $(target).innerHTML = `<span role="status">${total ? `${(page-1)*size+1}–${Math.min(page*size,total)} of ${total}` : '0'} ${kind==='alert'?'alerts':'sites'}</span><div class="pagination-actions"><button data-paginate="${kind}" data-step="-1" ${page===1?'disabled':''} aria-label="Previous ${kind} page">Previous</button><span>Page ${page} of ${pages}</span><button data-paginate="${kind}" data-step="1" ${page===pages?'disabled':''} aria-label="Next ${kind} page">Next</button></div>`;
}
function renderQueue() {
  const all = activeAlerts();
  $('queue-stats').innerHTML = ['Critical','Warning'].map(severity => statCard(severity,all.filter(e=>e.severity===severity).length,'Active conditions',severity==='Critical')).join('') + statCard('Needs acknowledgment',all.filter(e=>!state.acknowledged.has(e.id)).length,`${all.length} active alerts in total`);
  const events = filteredAlerts();
  workspace.alertPage = Math.min(workspace.alertPage,Math.max(1,Math.ceil(events.length/10)));
  $('queue-results').innerHTML = events.length ? `<table class="data-table alert-table"><caption class="sr-only">Active alerts sorted by severity, then oldest first</caption><thead><tr><th scope="col">Severity / site</th><th scope="col">Condition</th><th scope="col">Detected · CAT</th><th scope="col">Review status</th><th scope="col">Action</th></tr></thead><tbody>${events.slice((workspace.alertPage-1)*10,workspace.alertPage*10).map(event=>`<tr><td data-label="Severity / site">${statusChip(event.severity,severityClass(event.severity))}<div class="cell-sub">${siteLink(event.siteId)}</div></td><td data-label="Condition"><button class="text-button" data-record="${event.id}">${event.title}</button><p class="cell-sub">${event.description}</p></td><td data-label="Detected · CAT" class="mono">${timeLabel(event.minutesAgo)}<span class="cell-sub">08 Sep 2026</span></td><td data-label="Review status">${state.acknowledged.has(event.id)?'Acknowledged':'Needs acknowledgment'}</td><td data-label="Action"><button data-queue-ack="${event.id}" ${state.acknowledged.has(event.id)?'disabled':''} aria-label="Acknowledge ${event.siteId} ${event.title}">${state.acknowledged.has(event.id)?'Acknowledged':'Acknowledge'}</button></td></tr>`).join('')}</tbody></table>` : emptyResults(all.length?'No alerts match these filters':'No active alerts',all.length?'Change your filters or reset to see the full queue.':'All reporting sites are within the demo limits.');
  pagination('queue-pagination',events.length,workspace.alertPage,10,'alert');
}
function filteredSites() {
  const query = $('site-search').value.trim().toLowerCase();
  return fleet().filter(site => `${site.id} ${site.name ?? "equipment room"} ${regionFor(site)}`.toLowerCase().includes(query)
    && ($('site-region').value==='all' || regionFor(site)===$('site-region').value)
    && ($('site-condition').value==='all' || conditionFor(site)===$('site-condition').value));
}
function currentReading(site,key) {
  if(site.unknown) return 'Unknown';
  return key==='temperature'?`${site.temperature.toFixed(1)} °C`:key==='humidity'?`${site.humidity}% RH`:key==='smoke'?(site.smoke?'Detected':'Clear'):(site.power?'Lost':'Present');
}
function renderSites() {
  const summary = summarize(fleet()), events = activeAlerts();
  $('site-stats').innerHTML = statCard('Total sites',summary.total,'Sample equipment rooms') + statCard('Within limits',summary.normal,'Fresh readings · no active hazard') + statCard('Abnormal',summary.affected,'Distinct sites with current hazards',!!summary.affected) + statCard('Unknown / stale',summary.unknown,'Current conditions unconfirmed');
  const sites = filteredSites();
  workspace.sitePage = Math.min(workspace.sitePage,Math.max(1,Math.ceil(sites.length/12)));
  $('site-results').innerHTML = sites.length ? `<table class="data-table site-table"><caption class="sr-only">Equipment room inventory and current environmental conditions</caption><thead><tr><th scope="col">Site / region</th><th scope="col">Condition</th><th scope="col">Temperature</th><th scope="col">Humidity</th><th scope="col">Smoke / mains</th><th scope="col">Last report · CAT</th></tr></thead><tbody>${sites.slice((workspace.sitePage-1)*12,workspace.sitePage*12).map(site=>`<tr><td data-label="Site / region">${siteLink(site.id)}<span class="cell-sub">${regionFor(site)} · equipment room</span></td><td data-label="Condition">${statusChip(conditionLabel[conditionFor(site)],site.unknown?'unknown':conditionFor(site)==='abnormal'?'critical':'')}<span class="cell-sub">${events.filter(event=>event.siteId===site.id).length} active alerts</span></td><td class="mono" data-label="Temperature">${currentReading(site,'temperature')}</td><td class="mono" data-label="Humidity">${currentReading(site,'humidity')}</td><td data-label="Smoke / mains">Smoke: ${currentReading(site,'smoke')}<span class="cell-sub">Mains: ${currentReading(site,'power')}</span></td><td class="mono" data-label="Last report · CAT">${site.pending?'Never':site.unknown?'10:25':'10:30'}<span class="cell-sub">${site.unknown?'Stale · 5 min ago':'At sample snapshot'}</span></td></tr>`).join('')}</tbody></table>` : emptyResults('No sites match these filters','Try another site ID, region or condition.');
  pagination('site-pagination',sites.length,workspace.sitePage,12,'site');
}
function detailList(items) {
  return `<dl class="detail-list">${items.map(([label,value])=>`<div><dt>${label}</dt><dd>${value}</dd></div>`).join('')}</dl>`;
}
function renderSite() {
  const site = fleet().find(s=>s.id===workspace.siteId);
  if(!site) {
    $('site-page').innerHTML = `<a class="text-link" href="#sites">← All remote sites</a>${emptyResults('Site not in this sample dataset','Return to the inventory or select another demo dataset.')}`;
    return;
  }
  const events = activeAlerts().filter(e=>e.siteId===site.id);
  if(site.pending) {
    $('site-page').innerHTML = `<a class="text-link" href="#sites">? All remote sites</a><h2>${site.id} ? ${escapeHtml(site.name)}</h2><div class="notice">Awaiting first report ? no readings received. Current environmental conditions and actuator state are unknown.</div><button id="load-demo-readings">Load sample readings</button>${managementMarkup(site)}`;
    return;
  }
  const stale = site.unknown;
  const observed = stale?'10:25':'10:30';
  const last = stale?'Last known: ':'';
  const temperature2 = (site.temperature + .2).toFixed(1);
  $('site-page').innerHTML = `<a class="text-link" href="#sites">← All remote sites</a>
    <div class="workspace-intro"><div><p class="eyebrow">${regionFor(site).toUpperCase()} / EQUIPMENT ROOM</p><h2>${site.id} ? ${escapeHtml(site.name ?? 'Equipment room')}</h2><p>Monitoring node ${site.id.replace('SITE','NODE')} · ESP32 · sample diagnostics</p></div>${statusChip(conditionLabel[conditionFor(site)],stale?'unknown':conditionFor(site)==='abnormal'?'critical':'')}</div>
    <div class="notice"><strong>${stale?'Current conditions are unknown.':'Sample readings at 10:30 CAT.'}</strong> ${stale?'Last report: 08 Sep 2026, 10:25 CAT. Values below are last-known observations; unresolved hazards remain active.':'08 Sep 2026 · all values are simulated.'}</div>
    <div class="parameter-grid">${Object.entries(definitions).map(([key,definition])=>{
      const value = key==='temperature'?`${site.temperature.toFixed(1)} °C`:key==='humidity'?`${site.humidity}% RH`:key==='smoke'?(site.smoke?'Detected':'Clear'):(site.power?'Lost':'Present');
      return `<article class="parameter-card"><h3 class="parameter-label">${icon(definition.icon)}${definition.label}</h3><div class="site-reading mono">${stale?'Unknown':value}</div><p class="parameter-note">${stale?`Last known: ${value}`:ruleFor(site,key)}</p></article>`;
    }).join('')}</div>
    ${managementMarkup(site)}
    <div class="site-detail-grid">
      <section class="panel"><div class="panel-header"><div><h2>Node power & local response</h2><p>${last}observations at ${observed} CAT</p></div>${icon('battery_charging_full')}</div>${detailList([
        ['Monitoring-node supply',last+(site.power?'Battery backup':'Mains / charging')],
        ['Battery voltage',`${last}${site.power?'7.4':'8.1'} V`],
        ['Node current draw',`${last}${site.power?'160':'180'} mA`],
        ['Backup fan relay',last+(site.temperature>32?'On · local automatic response':'Off · automatic mode')],
        ['Measured backup runtime','Not available']
      ])}<p class="section-note">Fan relay state does not confirm airflow. Battery runtime needs measurement on the prototype.</p></section>
      <section class="panel"><div class="panel-header"><div><h2>Link & local storage</h2><p>Delivery visibility at the NOC</p></div>${icon('router')}</div>${detailList([
        ['Reporting',stale?'No fresh reports':'Reporting at snapshot'],
        ['Last report',`08 Sep 2026 · ${observed} CAT`],
        ['Communication link',last+'Wi-Fi · laboratory simulation'],
        ['Local SD storage',last+'Available'],
        ['Queue depth',stale?'Unknown · node unreachable':'0 messages at last report']
      ])}<p class="section-note">During an outage, the NOC cannot know the current local queue. Buffered alerts are forwarded by priority after reconnection.</p></section>
      <section class="panel"><div class="panel-header"><div><h2>Sensor cross-check</h2><p>${last}sample readings · ${observed} CAT</p></div>${icon('sensors')}</div>${detailList([
        ['DHT22 temperature',`${last}${site.temperature.toFixed(1)} °C`],
        ['DS18B20 temperature',`${last}${temperature2} °C`],
        ['Difference','0.2 °C · illustrative fixture'],
        ['DHT22 humidity',`${last}${site.humidity}% RH`],
        ['Alarm validation','Firmware evidence not available']
      ])}<p class="section-note">Two temperature readings support investigation; agreement alone does not establish that time-based alarm validation passed.</p></section>
      <section class="panel"><div class="panel-header"><div><h2>Active site alerts <span class="count">${events.length}</span></h2><p>Acknowledgment does not clear a hazard</p></div></div><div class="site-alerts">${events.length?events.map(e=>`<article class="site-alert"><div>${statusChip(e.severity,severityClass(e.severity))}<button class="text-button" data-record="${e.id}">${e.title}</button></div><p>${e.description}</p><span class="cell-sub">${timeLabel(e.minutesAgo)} CAT · ${state.acknowledged.has(e.id)?'Acknowledged':'Needs acknowledgment'}</span></article>`).join(''):emptyResults('No active alerts','This site is within the demo limits.')}</div></section>
    </div>`;
}
function renderRecord() {
  const event = activeAlerts().find(e=>e.id===workspace.recordId);
  if(!event) return;
  const delay = event.siteId==='SITE-006' && event.key!=='link' ? 2 : 0;
  $('record-title').textContent = event.title;
  $('record-body').innerHTML = `<div class="record-summary">${statusChip(event.severity,severityClass(event.severity))}${siteLink(event.siteId)}</div><p class="record-description">${event.description}</p>${detailList([
    ['Condition state',event.unknown?'Unresolved · current conditions unknown':'Active at sample snapshot'],
    ['Operator review',state.acknowledged.has(event.id)?'Acknowledged in this session':'Needs acknowledgment'],
    ['Detected',`08 Sep 2026 · ${timeLabel(event.minutesAgo)} CAT`],
    ['Received at NOC',`08 Sep 2026 · ${timeLabel(event.minutesAgo-delay)} CAT`],
    ['Delivery',event.key==='link'?'NOC reporting-gap event':delay?'Replayed after link recovery · 2 min delay (sample)':'Received without delay (sample)'],
    ['Delivery priority',event.key==='link'?'Not a node message':event.key==='smoke'||event.key==='power'?'P1 · fire / power':'P2 · threshold violation'],
    ['Trigger',ruleFor(fleet().find(s=>s.id===event.siteId),event.key) ?? 'No fresh reports in sample fixture'],
    ['Validation evidence','Not supplied by this prototype']
  ])}<p class="section-note">Severity and transport priority are separate. Detection and receipt times are simulated; they do not verify delivery or alarm-filtering targets.</p><div class="record-actions"><a class="button-link" href="#sites/${event.siteId}">Open site details</a><button class="primary-button" data-queue-ack="${event.id}" ${state.acknowledged.has(event.id)?'disabled':''}>${state.acknowledged.has(event.id)?'Acknowledged':'Acknowledge alert'}</button></div>`;
}
function renderWorkspace() {
  // Called by the overview after a scenario or acknowledgment change.
  if (workspace.page==='alerts') renderQueue();
  if (workspace.page==='sites') renderSites();
  if (workspace.page==='site') renderSite();
}
function route(moveFocus = true) {
  const hash = location.hash.slice(1);
  if(hash==='main' && moveFocus) { $('main').focus(); return; }
  workspace.page = hash==='alerts'?'alerts':hash==='sites'?'sites':hash.startsWith('sites/')?'site':'dashboard';
  workspace.siteId = workspace.page==='site'?hash.slice(6):null;
  ['overview','alerts','sites','site'].forEach(name=>$(name+'-page').hidden = (name==='overview'?'dashboard':name)!==workspace.page);
  document.body.classList.toggle('workspace-active',workspace.page!=='dashboard');
  const title = {dashboard:'Environmental Monitoring System',alerts:'Alerts',sites:'Remote Sites',site:'Remote Sites'}[workspace.page];
  document.querySelector('h1').textContent = title;
  document.title = `${title} · EMS`;
  document.querySelectorAll('[data-page]').forEach(link=>{
    const selected = link.dataset.page===(workspace.page==='site'?'sites':workspace.page);
    link.classList.toggle('selected',selected);
    if(selected) link.setAttribute('aria-current','page'); else link.removeAttribute('aria-current');
  });
  if($('record-detail').open) $('record-detail').close();
  if($('remove-site-dialog').open) $('remove-site-dialog').close();
  if($('site-editor').open) $('site-editor').close();
  renderWorkspace();
  if(workspace.page==='dashboard') requestAnimationFrame(drawChart);
  if(moveFocus) {
    $('main').focus();
    if(hash==='trends') $('trends').scrollIntoView(); else window.scrollTo(0,0);
  }
}
['alert','site'].forEach(kind=>{
  const form = $(kind+'-filters');
  form.addEventListener('submit',event=>event.preventDefault());
  form.addEventListener('input',()=>{workspace[kind+'Page']=1;renderWorkspace();});
  form.addEventListener('change',()=>{workspace[kind+'Page']=1;renderWorkspace();});
  form.addEventListener('reset',()=>{queueMicrotask(()=>{workspace[kind+'Page']=1;renderWorkspace();});});
});
$('scenario').addEventListener('change',()=>{
  workspace.alertPage=workspace.sitePage=1;
  $('alert-filters').reset();$('site-filters').reset();
  if($('record-detail').open) $('record-detail').close();
  renderWorkspace();
});
document.addEventListener('click',event=>{
  if(event.target.closest('#record-body a') && $('record-detail').open) $('record-detail').close();
  const record = event.target.closest('[data-record]');
  if(record){workspace.recordId=record.dataset.record;renderRecord();$('record-detail').showModal();return;}
  const ack = event.target.closest('[data-queue-ack]');
  if(ack){
    const id=ack.dataset.queueAck;
    if(!activeAlerts().some(e=>e.id===id)) return;
    state.acknowledged.add(id);render();
    if($('record-detail').open){renderRecord();$('close-record').focus();}
    else {
      // The acknowledged row may disappear under the unacknowledged filter.
      const next = $('queue-results').querySelector('[data-queue-ack]:not(:disabled)');
      (next || $('alert-review')).focus();
    }
    $('announcement').textContent='Alert acknowledged. The condition remains active.';return;
  }
  const page = event.target.closest('[data-paginate]');
  if(page){const kind=page.dataset.paginate;workspace[kind+'Page']+=Number(page.dataset.step);renderWorkspace();$(kind==='alert'?'queue-results':'site-results').scrollIntoView({block:'start'});document.querySelector(`[data-paginate="${kind}"]:not(:disabled)`)?.focus();}
});
$('close-record').addEventListener('click',()=>$('record-detail').close());
function fanMode(site) {
  const saved=management.settings.get(site.id);
  return saved?.fan&&saved.fan!=='auto'&&saved.fanExpiresAt>Date.now()?saved.fan:'auto';
}
function fanState(site) {
  const mode = fanMode(site);
  return mode==='auto' ? `${abnormal(site,'temperature')?'On':'Off'} · automatic mode` : `${mode==='on'?'On':'Off'} · manual override`;
}
function managementMarkup(site) {
  const limits=limitsFor(site), mode=fanMode(site);
  return `<section class="panel"><div class="panel-header"><div><h2>Manage site</h2><p>Sample session only · no commands are sent to hardware</p></div><button id="remove-site">Remove site</button></div><div class="management-grid">
    <div><h3>Backup fan</h3><p class="workspace-note">${site.unknown?'Control unavailable until fresh readings arrive.':`Simulated relay: ${fanState(site)}. Automatic mode follows the temperature limit. Manual overrides last five minutes.`}</p><div class="fan-controls" role="group" aria-label="Fan mode">${[['auto','Automatic'],['on','Turn on'],['off','Turn off']].map(([value,label])=>`<button data-fan="${value}" aria-pressed="${mode===value}" ${site.unknown?'disabled':''}>${label}</button>`).join('')}</div><p id="fan-feedback" role="status" class="workspace-note"></p></div>
    <form id="threshold-form" class="management-form"><h3>Temperature threshold</h3><p class="workspace-note">Applies to this site. Saving recalculates sample conditions and trends; it does not confirm physical recovery.</p>
      <label>High temperature (°C)<input id="limit-temperature" type="number" step="0.1" min="-40" max="80" required value="${limits.temperature}"></label>

      <p id="threshold-feedback" role="status" class="workspace-note">${site.unknown&&!site.pending?'Threshold edits are unavailable while readings are stale; existing hazards stay unresolved.':'Temperature controls alerts. Humidity is display-only.'}</p><button type="submit" ${site.unknown&&!site.pending?'disabled':''}>Save temperature limit</button>
    </form></div></section>`;
}
function addManagedSite(id,name,region) {
  id=id.trim().toUpperCase(); name=name.trim();
  if(!/^SITE-\d{3,6}$/.test(id)) throw new Error('Use a site ID such as SITE-241 (3–6 digits).');
  if(fleet().some(site=>site.id===id) || management.removed.has(id)) throw new Error('This site ID is already used in this session. Choose a different ID.');
  if(!name || name.length>60) throw new Error('Enter a room name of 1–60 characters.');
  if(!['Southern','Central','Northern'].includes(region)) throw new Error('Choose a valid region.');
  management.added.push({id,name,region,number:Number(id.slice(5)),temperature:null,humidity:null,smoke:null,power:null,observedAt:null,unknown:true,pending:true});
  return id;
}
function removeManagedSite(id) {
  if(!fleet().some(site=>site.id===id)) throw new Error('Site is no longer available.');
  management.removed.add(id);
  [...state.acknowledged].filter(key=>key.startsWith(id+'-')).forEach(key=>state.acknowledged.delete(key));
}
function saveThresholds(id,temperature,humidityLow,humidityHigh) {
  const site=fleet().find(site=>site.id===id);
  if(!site) throw new Error('Site is no longer available.');
  if(site.unknown&&!site.pending) throw new Error('Fresh readings are required before changing thresholds.');
  const stored=limitsFor(site);humidityLow ??= stored.humidityLow;humidityHigh ??= stored.humidityHigh;
  if(!Number.isFinite(temperature)||temperature < -40||temperature > 80) throw new Error('Use a temperature from −40 to 80 °C.');
  if(![humidityLow,humidityHigh].every(Number.isFinite)||humidityLow < 0||humidityHigh > 100||humidityLow>=humidityHigh) throw new Error('Saved humidity references are invalid. Refresh site settings.');
  management.settings.set(id,{...management.settings.get(id),limits:{temperature,humidityLow,humidityHigh}});
  const active=new Set(activeAlerts().map(e=>e.id));
  [...state.acknowledged].filter(key=>!active.has(key)).forEach(key=>state.acknowledged.delete(key));
}
function setFanMode(id,mode) {
  const site=fleet().find(site=>site.id===id);
  if(!site || site.unknown) throw new Error('Fan control requires a site with fresh readings.');
  if(!['auto','on','off'].includes(mode)) throw new Error('Choose Automatic, Turn on or Turn off.');
  management.settings.set(id,{...management.settings.get(id),fan:mode,fanExpiresAt:mode==='auto'?0:Date.now()+300000});
}
$('add-site').addEventListener('click',()=>{
  $('create-site-error').textContent=''; $('site-editor').showModal();
});
$('create-site-form').addEventListener('submit',event=>{
  event.preventDefault();
  try {
    const id=addManagedSite($('new-site-id').value,$('new-site-name').value,$('new-site-region').value);
    $('site-editor').close();render();location.hash=`sites/${id}`;
    $('announcement').textContent=`${id} added. Awaiting its first report.`;
  } catch(error) { $('create-site-error').textContent=error.message; }
});
$('site-page').addEventListener('submit',event=>{
  if(event.target.id!=='threshold-form') return;
  event.preventDefault();
  try {
    const read=id=>$(id).value.trim()===''?NaN:Number($(id).value);
    saveThresholds(workspace.siteId,read('limit-temperature'));
    render();$('threshold-feedback').textContent='Thresholds saved for this sample session.';
    $('limit-temperature').focus();$('announcement').textContent='Site thresholds saved. Sample conditions recalculated.';
  } catch(error) { $('threshold-feedback').textContent=error.message; }
});
$('site-page').addEventListener('click',event=>{
  const fan=event.target.closest('[data-fan]');
  if(fan) {
    try { setFanMode(workspace.siteId,fan.dataset.fan);renderSite();$('fan-feedback').textContent='Fan mode updated in the simulator. No hardware command sent.';$('site-page').querySelector(`[data-fan="${fan.dataset.fan}"]`)?.focus(); }
    catch(error) { $('fan-feedback').textContent=error.message; }
  }
  if(event.target.closest('#remove-site')) {
    workspace.removalId=workspace.siteId;
    const count=activeAlerts().filter(e=>e.siteId===workspace.siteId).length;
    $('remove-site-description').textContent=`Remove ${workspace.siteId} from the inventory? This will also hide ${count} active alerts for this site.`;
    $('remove-site-dialog').showModal();
  }
  if(event.target.closest('#load-demo-readings')) {
    const site=management.added.find(s=>s.id===workspace.siteId);
    if(site?.pending) { Object.assign(site,{pending:false,unknown:false,temperature:24,humidity:45,smoke:false,power:false,observedAt:SNAPSHOT});render();$('main').focus(); }
  }
});
$('confirm-remove-site').addEventListener('click',()=>{
  removeManagedSite(workspace.removalId);$('remove-site-dialog').close();render();location.hash='sites';
  $('announcement').textContent='Site removed from this sample session.';
});
document.addEventListener('click',event=>{
  const close=event.target.closest('[data-close-management]');
  if(close) $(close.dataset.closeManagement).close();
});
window.addEventListener('hashchange',()=>route());
route(false);
