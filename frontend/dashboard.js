'use strict';
// All fleet records, alerts and histories are deterministic UI fixtures, not telemetry.
const $ = id => document.getElementById(id);
const SNAPSHOT = '2026-09-08T10:30:00+02:00';
const state = { scenario: 'fleet', hours: 1, focus: null, acknowledged: new Set() };
const management = { added: [], removed: new Set(), settings: new Map() };
const defaultLimits = { temperature: 32, humidityLow: 30, humidityHigh: 60 };
function limitsFor(site) { return management.settings.get(site.id)?.limits ?? defaultLimits; }
function ruleFor(site, key) {
  const limits = limitsFor(site);
  return key==='temperature' ? `Above ${limits.temperature} °C` : key==='humidity' ? 'Display only' : definitions[key]?.rule;
}
const chartSeries = {
  temperature: { label: 'Temperature', color: '#b45309', dash: [], style: 'solid' },
    smoke: { label: 'Smoke', color: '#be123c', dash: [2,3], style: 'dotted' },
  power: { label: 'Mains loss', color: '#6d28d9', dash: [9,3], style: 'dashed' }
};
const definitions = {
  temperature: { label: 'Temperature', icon: 'device_thermostat', problem: 'above limit', rule: 'Above 32 °C', severity: 'Critical' },
  humidity: { label: 'Humidity', icon: 'humidity_percentage', problem: 'reporting humidity', rule: 'Display only', severity: 'Warning' },
  smoke: { label: 'Smoke', icon: 'detector_smoke', problem: 'with smoke detected', rule: 'Smoke detection', severity: 'Critical' },
  power: { label: 'Mains power', icon: 'electrical_services', problem: 'with mains lost', rule: 'Mains supply unavailable', severity: 'Critical' }
};
const icon = name => `<span class="material-symbols-outlined" aria-hidden="true">${name}</span>`;
const severityClass = severity => severity.toLowerCase();
function fleet() {
  const normal = state.scenario === 'normal';
  const count = state.scenario === 'demo' ? 2 : 240;
  return Array.from({length: count}, (_, index) => {
    const number = index + 1;
    const unknown = !normal && count > 2 && (number === 3 || number >= (state.scenario === 'outage' ? 216 : 237));
    return {
      id: `SITE-${String(number).padStart(3,'0')}`, number,
      temperature: !normal && number <= 6 ? +(33.2 + number * .3).toFixed(1) : +(23 + number % 22 / 10).toFixed(1),
      humidity: !normal && number >= 5 && number <= 8 ? 63 + number % 4 : 42 + number % 12,
      smoke: !normal && number === 1,
      power: !normal && [2,3,6,7,8,9,10,11].includes(number),
      unknown,
      observedAt: unknown ? '2026-09-08T10:25:00+02:00' : SNAPSHOT
    };
  }).concat(management.added).filter(site=>!management.removed.has(site.id));
}
function abnormal(site, key) {
  if (site.pending) return false;
  const limits = limitsFor(site);
  if (key === 'temperature') return site.temperature > limits.temperature;
  if (key === 'humidity') return false;
  return site[key];
}
function summarize(sites) {
  const known = sites.filter(site => !site.unknown);
  const affected = known.filter(site => Object.keys(definitions).some(key => abnormal(site,key)));
  return {
    total: sites.length, known: known.length, unknown: sites.length-known.length,
    affected: affected.length, normal: known.length-affected.length,
    counts: Object.fromEntries(Object.keys(definitions).map(key => [key,known.filter(site => abnormal(site,key)).length]))
  };
}
function eventDescription(site, key) {
  const reading = key === 'temperature' ? `${site.temperature.toFixed(1)} °C · ${ruleFor(site,key)}` :
    key === 'humidity' ? `${site.humidity}% RH · ${ruleFor(site,key)}` :
    key === 'smoke' ? 'Smoke detected · immediate attention' : 'Mains supply lost';
  return site.unknown ? `Last known: ${reading} · unresolved` : reading;
}
function activeAlerts(sites = fleet()) {
  const events = [];
  sites.forEach(site => {
    Object.entries(definitions).forEach(([key,definition]) => {
      if (abnormal(site,key)) events.push({
        id: `${site.id}-${key}`, siteId: site.id, key, severity: definition.severity,
        title: key === 'smoke' ? 'Smoke detected' : key === 'power' ? 'Mains power lost' : `${definition.label} outside limits`,
        description: eventDescription(site,key), unknown: site.unknown,
        minutesAgo: key === 'smoke' ? 2 : 6 + site.number % 12,
        // Historical sample onset used to derive the fleet chart from the same events.
        startedAgo: key === 'smoke' ? 2 : 6 + site.number % 12
      });
    });
    if (site.unknown) events.push({id:`${site.id}-link`,siteId:site.id,key:'link',severity:'Warning',title:'Current conditions unknown',description:site.pending?'Awaiting first report · no readings received':'No fresh readings · last contact 10:25 CAT',unknown:true,minutesAgo:site.pending?0:3});
  });
  const rank = {Critical:0,Warning:1};
  return events.sort((a,b) => rank[a.severity]-rank[b.severity] || b.minutesAgo-a.minutesAgo || a.id.localeCompare(b.id));
}
function timeLabel(minutesAgo) {
  const minute = ((630-minutesAgo)%1440+1440)%1440;
  return `${String(Math.floor(minute/60)).padStart(2,'0')}:${String(minute%60).padStart(2,'0')}`;
}
function renderSummary(sites, events) {
  const summary = summarize(sites);
  $('summary').innerHTML = `<span><strong>${summary.total}</strong> sites monitored</span><span class="normal-summary"><strong>${summary.normal}</strong> within limits</span><span class="${summary.affected?'abnormal-summary':''}"><strong>${summary.affected}</strong> with abnormal conditions</span><span class="unknown-summary"><strong>${summary.unknown}</strong> unknown / stale</span>`;
  $('parameters').innerHTML = Object.entries(definitions).map(([key,definition]) => `
    <article class="parameter-card${key==='humidity'?'':summary.counts[key] ? (key==='smoke'?' smoke-active':` urgent condition-${severityClass(definition.severity)}`):(summary.known > 0 && summary.unknown === 0 ? ' condition-normal' : '')}">
      <h2 class="parameter-label">${icon(definition.icon)}${definition.label}</h2>
      <div class="parameter-value"><strong>${key==='humidity'?summary.known:summary.counts[key]}</strong><span>${(key==='humidity'?summary.known:summary.counts[key])===1?'site':'sites'} ${definition.problem}</span></div>
      <p class="parameter-note">${key==='humidity'?'Display only · ':''}${summary.known} sites reporting · ${summary.unknown} unknown</p>
    </article>`).join('');
  $('alert-count').textContent = $('nav-count').textContent = events.length;
  $('severity-summary').innerHTML = ['Critical','Warning'].map(severity => `<span class="${events.some(event=>event.severity===severity)?severityClass(severity):''}"><strong>${events.filter(event=>event.severity===severity).length}</strong> ${severity.toLowerCase()}</span>`).join('');
}
function eventMarkup(event, inDialog = false) {
  const selected = state.focus === event.siteId;
  const acknowledged = state.acknowledged.has(event.id);
  return `<article class="alert-item">
    <div class="alert-top"><span class="status ${severityClass(event.severity)}">${event.severity}</span><span>${event.siteId}</span><time datetime="2026-09-08T${timeLabel(event.minutesAgo)}:00+02:00">${timeLabel(event.minutesAgo)} CAT</time></div>
    <div class="alert-bottom"><div><h3>${event.title}${acknowledged?' · acknowledged':''}</h3><p>${event.description}</p></div>${inDialog?
      `<div class="alert-actions"><button data-inspect="${event.siteId}" aria-label="Inspect ${event.siteId}">Inspect</button><button data-ack="${event.id}" ${acknowledged?'disabled':''} aria-label="Acknowledge ${event.siteId} ${event.title}">${acknowledged?'Acknowledged':'Acknowledge'}</button></div>`:
      `<button data-focus="${event.siteId}" aria-pressed="${selected}" aria-label="Inspect ${event.siteId} for ${event.title}">${selected?'In focus':'Inspect'}</button>`}</div>
  </article>`;
}
function renderAlerts(events) {
  $('alert-list').innerHTML = events.length ? events.slice(0,3).map(event=>eventMarkup(event)).join('') :
    `<div class="empty-state">${icon('check_circle')}<h3>No active alerts</h3><p>All reporting sites are within the demo limits.</p></div>`;
  const criticalCount = events.filter(event=>event.severity==='Critical').length;
  const shownCriticals = events.slice(0,3).filter(event=>event.severity==='Critical').length;
  $('alert-coverage').textContent = events.length ? `Top ${Math.min(3,events.length)} of ${events.length} alerts${criticalCount>shownCriticals?` · ${criticalCount-shownCriticals} more critical alerts`:''}` : 'No conditions need attention';
  $('all-alerts').textContent = `Review all ${events.length} alerts`;
  $('all-alerts').disabled = !events.length;
}
function renderFocus(sites, events) {
  const site = sites.find(item=>item.id===state.focus);
  $('focus').classList.toggle('has-critical', !!site && events.some(event => event.siteId === site.id && event.severity === 'Critical'));
  $('focus-heading').textContent = site ? `${site.id} · equipment room` : 'No room needs attention';
  $('focus-status').className = 'status';
  if (!site) {
    $('focus-status').className = sites.length ? 'status normal' : 'status';
    $('focus-status').textContent = sites.length?'All normal':'No sites';
    $('focus-metrics').innerHTML = '';
    $('focus-note').textContent = 'No priority room to inspect. Fleet conditions remain visible above.';
    $('focus-freshness').textContent = `${sites.length} sites reporting at 10:30 CAT`;
    return;
  }
  const event = events.find(item=>item.siteId===site.id);
  $('focus-status').textContent = site.unknown ? 'Unknown / stale' : event.severity;
  $('focus-status').className = `status ${site.unknown?'unknown':severityClass(event.severity)}`;
  if(site.pending) {
    $('focus-metrics').innerHTML='';
    $('focus-note').textContent='Awaiting first report. No environmental readings have been received.';
    $('focus-freshness').textContent='Never reported · current conditions unknown';
    return;
  }
  const readings = [
    ['temperature','Temperature',site.temperature.toFixed(1),'°C',abnormal(site,'temperature')?'Above limit':'Within limit'],
    ['humidity','Humidity',site.humidity,'% RH','Display only'],
    ['smoke','Smoke',site.smoke?'Detected':'Clear','',site.smoke?'Critical':'No smoke detected'],
    ['power','Mains',site.power?'Lost':'Present','',site.power?'Supply unavailable':'Supply available']
  ];
  $('focus-metrics').innerHTML = readings.map(([key,label,value,unit,note]) => {
    const severity = key==='humidity'?'display-only':site.unknown ? 'unknown' : abnormal(site,key) ? severityClass(definitions[key].severity) : 'normal';
    return `<div class="metric"><p class="metric-label">${label}</p><div class="reading reading-${severity}${unit?'':' word'}">${site.unknown?(unit?'—':'Unknown'):value}${unit?`<small>${unit}</small>`:''}</div><p class="metric-note">${site.unknown?`Last: ${value}${unit?' '+unit:''}`:note}</p></div>`;
  }).join('');
  $('focus-note').textContent = site.unknown ? 'Last reported hazards remain unresolved until fresh readings confirm recovery.' : event.key==='smoke'?'Smoke detected at this room. Prioritize immediate investigation.':event.description;
  $('focus-freshness').textContent = site.unknown?'Last contact 10:25 CAT · current conditions cannot be confirmed':'Reading at 10:30 CAT · selected from priority alerts';
}
function render() {
  const sites = fleet(), events = activeAlerts(sites);
  if (!events.some(event=>event.siteId===state.focus)) state.focus = events[0]?.siteId ?? null;
  renderSummary(sites,events);
  renderAlerts(events);
  renderFocus(sites,events);
  drawChart();
  if (typeof renderWorkspace === 'function') renderWorkspace();
}
function trendSeries(sites, key, hours) {
  // Count abnormal reporting sites at each historical point. Unknown sites are
  // excluded once stale, not plotted as recovered. Endpoints match headline counts.
  const events = activeAlerts(sites).filter(event=>event.key===key);
  const ages = new Set(Array.from({length:25},(_,index)=>hours*60*(1-index/24)));
  events.forEach(event=>{if(event.startedAgo<=hours*60) ages.add(event.startedAgo);});
  if(sites.some(site=>site.unknown) && hours*60>=5) ages.add(5);
  return [...ages].sort((a,b)=>b-a).map(age=>({
    fraction:1-age/(hours*60),
    value:events.filter(event=>age<=event.startedAgo && (!event.unknown || age>5)).length
  }));
}
function drawChart() {
  const canvas = $('chart'), rect = canvas.getBoundingClientRect();
  if (!rect.width || !rect.height) return;
  const sites = fleet(), summary = summarize(sites);
  const lines = Object.entries(chartSeries).map(([key,series]) => ({
    key, ...series, points: trendSeries(sites,key,state.hours)
  }));
  $('chart-legend').innerHTML = lines.map(line => `<li><i aria-hidden="true" style="border-color:${line.color};border-top-style:${line.style}"></i><span>${line.label}</span><strong>${summary.counts[line.key]}</strong></li>`).join('');
  const ratio = window.devicePixelRatio || 1;
  canvas.width = Math.round(rect.width*ratio); canvas.height = Math.round(rect.height*ratio);
  const ctx = canvas.getContext('2d'); ctx.scale(ratio,ratio);
  const width=rect.width,height=rect.height,left=27,right=12,top=12,bottom=20;
  const max=Math.max(4,Math.ceil(Math.max(...lines.flatMap(line=>line.points.map(point=>point.value)))/4)*4);
  const x=fraction=>left+fraction*(width-left-right),y=value=>top+(max-value)/max*(height-top-bottom);
  ctx.font='10px Inter, Arial'; ctx.fillStyle='#585f6c'; ctx.textBaseline='middle';
  for(let tick=0;tick<=4;tick++) {
    const value=max*tick/4; ctx.strokeStyle='#e5e7eb';ctx.lineWidth=1;
    ctx.beginPath();ctx.moveTo(left,y(value));ctx.lineTo(width-right,y(value));ctx.stroke();ctx.fillText(value,4,y(value));
  }
  lines.forEach(line=>{
    ctx.strokeStyle=line.color;ctx.lineWidth=2;ctx.setLineDash(line.dash);ctx.beginPath();
    line.points.forEach((point,index)=>{
      if(!index) ctx.moveTo(x(point.fraction),y(point.value));
      else {ctx.lineTo(x(point.fraction),y(line.points[index-1].value));ctx.lineTo(x(point.fraction),y(point.value));}
    });
    ctx.stroke();
  });
  ctx.setLineDash([]);ctx.textBaseline='bottom';ctx.fillStyle='#585f6c';
  [0,.5,1].forEach(fraction=>{ctx.textAlign=fraction===0?'left':fraction===1?'right':'center';ctx.fillText(timeLabel(state.hours*60*(1-fraction)),x(fraction),height-1);});
  $('trend-description').textContent=`Affected sites · all four conditions · ${state.hours}h · CAT`;
  $('chart-note').textContent=summary.unknown?`${summary.unknown} sites currently unknown; a drop can reflect lost reporting, not recovery.`:'Reporting sites only · counts of affected sites, not average readings.';
  const readings=lines.map(line=>`${line.label}: ${summary.counts[line.key]} affected sites`).join('; ');
  canvas.setAttribute('aria-label',`${state.hours}-hour sample environmental trends across ${summary.total} sites. ${readings}. ${summary.unknown} unknown sites. ${$('chart-note').textContent}`);
}
function renderDialog() {
  const events = activeAlerts();
  $('detail-title').textContent=`Active alerts (${events.length})`;
  $('detail-body').innerHTML=events.map(event=>eventMarkup(event,true)).join('');
}
$('scenario').addEventListener('change',event=>{state.scenario=event.target.value;state.focus=null;state.acknowledged.clear();management.added=[];management.removed.clear();management.settings.clear();render();});
$('period').addEventListener('change',event=>{state.hours=Number(event.target.value);drawChart();});
$('alert-list').addEventListener('click',event=>{
  const button=event.target.closest('[data-focus]');if(!button)return;
  state.focus=button.dataset.focus;render();
  $('announcement').textContent=`Room in focus updated to ${state.focus}.`;
  $('alert-list').querySelector(`[data-focus="${state.focus}"]`)?.focus();
});
$('all-alerts').addEventListener('click',()=>{renderDialog();$('detail').showModal();});
$('close-detail').addEventListener('click',()=>$('detail').close());
$('detail-body').addEventListener('click',event=>{
  const inspect=event.target.closest('[data-inspect]');
  if(inspect){state.focus=inspect.dataset.inspect;$('detail').close();render();$('focus').focus();$('announcement').textContent=`Room in focus updated to ${state.focus}.`;return;}
  const button=event.target.closest('[data-ack]');if(!button)return;
  state.acknowledged.add(button.dataset.ack);
  // Keep the existing dialog nodes and focus stable when acknowledging a long queue.
  button.textContent='Acknowledged';button.disabled=true;
  button.closest('.alert-item').querySelector('h3').append(' · acknowledged');
  render();$('announcement').textContent='Alert acknowledged. The condition remains active.';
});
const mobileSidebar = window.matchMedia('(max-width: 759px)');
let sidebarOpen = !mobileSidebar.matches;
function setSidebarOpen(open, moveFocus = false) {
  const sidebar = $('sidebar');
  const focusWasInside = sidebar.contains(document.activeElement);
  sidebarOpen = open;
  sidebar.hidden = !open;
  document.body.classList.toggle('sidebar-collapsed', !open);
  document.body.classList.toggle('sidebar-open', open);
  $('sidebar-backdrop').hidden = !(open && mobileSidebar.matches);
  $('main').inert = open && mobileSidebar.matches;
  $('sidebar-toggle').setAttribute('aria-expanded', String(open));
  $('sidebar-toggle').setAttribute('aria-label', open ? 'Close sidebar' : 'Open sidebar');
  $('sidebar-toggle').title = open ? 'Close sidebar' : 'Open sidebar';
  $('sidebar-toggle-icon').textContent = open ? 'menu_open' : 'menu';
  if (!open && (moveFocus || focusWasInside)) $('sidebar-toggle').focus();
  else if (open && mobileSidebar.matches && moveFocus) $('sidebar-close').focus();
}
$('sidebar-toggle').addEventListener('click', () => setSidebarOpen(!sidebarOpen, true));
$('sidebar-close').addEventListener('click', () => setSidebarOpen(false, true));
$('sidebar-backdrop').addEventListener('click', () => setSidebarOpen(false, true));
$('sidebar').addEventListener('click', event => {
  if (mobileSidebar.matches && event.target.closest('a')) setSidebarOpen(false, true);
});
document.addEventListener('keydown', event => {
  if (event.key === 'Escape' && sidebarOpen && !$('detail').open && !$('record-detail').open && !$('site-editor').open && !$('remove-site-dialog').open) setSidebarOpen(false, true);
});
mobileSidebar.addEventListener('change', () => setSidebarOpen(!mobileSidebar.matches));
setSidebarOpen(sidebarOpen);
new ResizeObserver(drawChart).observe($('chart').parentElement);
render();
