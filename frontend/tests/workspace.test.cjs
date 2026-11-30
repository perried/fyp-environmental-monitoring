// Dependency-free behavior checks. The DOM stub does not verify browser layout/focus.
const { test } = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');

function app() {
  const elements = new Map();
  function element(id) {
    if (!elements.has(id)) elements.set(id, {
      id, value: /severity|review|condition|region/.test(id) ? 'all' : '',
      textContent: '', innerHTML: '', hidden: false, open: false, dataset: {},
      listeners: {}, classList: { toggle() {} },
      addEventListener(name, callback) { (this.listeners[name] ??= []).push(callback); },
      dispatch(name, target = this) { for (const fn of this.listeners[name] ?? []) fn({ target, preventDefault() {} }); },
      setAttribute() {}, removeAttribute() {}, contains() { return false; },
      querySelector() { return null; }, focus() {}, scrollIntoView() {},
      getBoundingClientRect() { return { width: 0, height: 0 }; },
      showModal() { this.open = true; }, close() { this.open = false; },
      reset() {
        const kind = id.startsWith('alert') ? 'alert' : 'site';
        for (const [key, el] of elements) if (key.startsWith(kind+'-') && /search|severity|review|condition|region/.test(key)) el.value = key.endsWith('search') ? '' : 'all';
        this.dispatch('reset');
      }
    });
    return elements.get(id);
  }
  const document = {
    getElementById: element, body: element('body'),
    querySelector: () => element('heading'), querySelectorAll: () => [],
    addEventListener: (...args) => element('document').addEventListener(...args)
  };
  const context = vm.createContext({ document, location: { hash: '' },
    window: { matchMedia: () => ({ matches: false, addEventListener() {} }), addEventListener() {}, scrollTo() {} },
    ResizeObserver: class { observe() {} }, requestAnimationFrame: fn => fn(), queueMicrotask: fn => fn()
  });
  for (const filename of ['dashboard.js','workspace.js']) vm.runInContext(fs.readFileSync(path.join(__dirname,'..',filename),'utf8'),context);
  return { element, run: code => vm.runInContext(code,context) };
}

test('all scenarios reconcile overview, inventory and queue; stale hazards remain active', () => {
  const { run, element } = app();
  for (const scenario of ['fleet','normal','outage','demo']) {
    run(`state.scenario='${scenario}'; render(); location.hash='#sites'; route(false)`);
    const summary = JSON.parse(run('JSON.stringify(summarize(fleet()))'));
    assert.equal(summary.normal+summary.affected+summary.unknown,summary.total);
    assert.match(element('site-stats').innerHTML,new RegExp(`<strong>${summary.total}</strong>`));
    assert.equal(run('filteredSites().length'),summary.total);
    assert.equal(Number(element('nav-count').textContent),run('activeAlerts().length'));
    run("location.hash='#alerts'; route(false)");
    assert.equal(run('filteredAlerts().length'),run('activeAlerts().length'));
    if (summary.unknown) {
      assert.equal(run("activeAlerts().filter(e=>e.siteId==='SITE-003').length"),3);
      assert.equal(run("conditionFor(fleet()[2])"),'unknown');
    }
  }
});

test('alert filters combine; acknowledgment never clears the underlying condition', () => {
  const { run, element } = app();
  element('alert-search').value='site-001'; element('alert-severity').value='Critical'; element('alert-condition').value='smoke';
  assert.equal(run('filteredAlerts().length'),1);
  const original = run('activeAlerts().length');
  run("state.acknowledged.add('SITE-001-smoke')");
  element('alert-review').value='new'; assert.equal(run('filteredAlerts().length'),0);
  element('alert-review').value='ack'; assert.equal(run('filteredAlerts().length'),1);
  assert.equal(run('activeAlerts().length'),original);
  assert.equal(run('summarize(fleet()).counts.smoke'),1);
  element('alert-condition').value='power'; assert.equal(run('filteredAlerts().length'),0);
});

test('inventory search, regions, condition and pagination behave together', () => {
  const { run, element } = app();
  element('site-region').value='Northern'; assert.equal(run('filteredSites().length'),80);
  element('site-condition').value='unknown'; assert.equal(run('filteredSites().length'),3);
  element('site-search').value='SITE-003'; assert.equal(run('filteredSites().length'),1);
  run('workspace.sitePage=20; renderSites()'); assert.equal(run('workspace.sitePage'),1);
  assert.match(element('site-pagination').innerHTML,/1–1 of 1/);
  element('site-search').value='<script>'; run('renderSites()');
  assert.match(element('site-results').innerHTML,/No sites match/);
  assert.doesNotMatch(element('site-results').innerHTML,/<script>/);
});

test('site routes expose stale evidence, healthy details and missing-site state', () => {
  const { run, element } = app();
  run("location.hash='#sites/SITE-003'; route(false)");
  assert.equal(element('overview-page').hidden,true);
  assert.equal(element('site-page').hidden,false);
  assert.match(element('site-page').innerHTML,/Current conditions are unknown/);
  assert.match(element('site-page').innerHTML,/Unknown · node unreachable/);
  assert.match(element('site-page').innerHTML,/Last known: 34.1 °C/);
  run("location.hash='#sites/SITE-020'; route(false)");
  assert.match(element('site-page').innerHTML,/No active alerts/);
  run("location.hash='#sites/<img>'; route(false)");
  assert.match(element('site-page').innerHTML,/Site not in this sample dataset/);
  assert.doesNotMatch(element('site-page').innerHTML,/<img>/);
  run("location.hash='#dashboard'; route(false)");
  assert.equal(element('overview-page').hidden,false);
});

test('alert detail separates delayed delivery, operator review and transport priority', () => {
  const { run, element } = app();
  run("workspace.recordId='SITE-006-power'; renderRecord()");
  assert.match(element('record-body').innerHTML,/10:18 CAT/);
  assert.match(element('record-body').innerHTML,/10:20 CAT/);
  assert.match(element('record-body').innerHTML,/Replayed after link recovery/);
  assert.match(element('record-body').innerHTML,/P1 · fire \/ power/);
  run("workspace.recordId='SITE-003-link'; renderRecord()");
  assert.match(element('record-body').innerHTML,/NOC reporting-gap event/);
  assert.match(element('record-body').innerHTML,/Not a node message/);
});

test('scenario control clears acknowledgments and filters across pages', () => {
  const { run, element } = app();
  run("state.acknowledged.add('SITE-001-smoke'); location.hash='#alerts'; route(false)");
  element('alert-search').value='SITE-001';
  element('scenario').value='normal'; element('scenario').dispatch('change');
  assert.equal(run('state.acknowledged.size'),0);
  assert.equal(element('alert-search').value,'');
  assert.match(element('queue-results').innerHTML,/No active alerts/);
  assert.equal(run('summarize(fleet()).normal'),240);
});

test('new sites start unknown, reject duplicate IDs and render user names safely', () => {
  const { run, element }=app();
  run(`addManagedSite('SITE-241','<img src=x onerror=alert(1)>','Central'); render()`);
  assert.equal(run('fleet().length'),241);
  assert.equal(run('summarize(fleet()).unknown'),6);
  assert.equal(run("activeAlerts().filter(e=>e.siteId==='SITE-241').length"),1);
  run("location.hash='#sites/SITE-241'; route(false)");
  assert.match(element('site-page').innerHTML,/Awaiting first report/);
  assert.match(element('site-page').innerHTML,/&lt;img/);
  assert.doesNotMatch(element('site-page').innerHTML,/<img/);
  assert.throws(()=>run("addManagedSite('SITE-241','Other','Central')"),/already used/);
  assert.throws(()=>run("addManagedSite('bad-id','Other','Central')"),/site ID/);
  assert.throws(()=>run("setFanMode('SITE-241','on')"),/fresh readings/);
});

test('threshold changes affect shared counts and descriptions, validate bounds, retain stale hazards', () => {
  const { run }=app();
  const before=run('summarize(fleet()).counts.temperature');
  run("saveThresholds('SITE-020',20,30,60)");
  assert.equal(run('summarize(fleet()).counts.temperature'),before+1);
  assert.match(run("activeAlerts().find(e=>e.id==='SITE-020-temperature').description"),/Above 20 °C/);
  run("saveThresholds('SITE-020',40,30,60)");
  assert.equal(run('summarize(fleet()).counts.temperature'),before);
  assert.throws(()=>run("saveThresholds('SITE-020',NaN,30,60)"),/temperature/);
  assert.throws(()=>run("saveThresholds('SITE-020',32,60,30)"),/humidity references/);
  assert.throws(()=>run("saveThresholds('SITE-003',40,30,60)"),/Fresh readings/);
  assert.equal(run("activeAlerts().filter(e=>e.siteId==='SITE-003').length"),3);
});

test('fan override is per-site, automatic follows its limit and does not clear alarms', () => {
  const { run }=app();
  const alerts=run('activeAlerts().length');
  run("setFanMode('SITE-001','off')");
  assert.match(run('fanState(fleet()[0])'),/Off · manual override/);
  assert.equal(run('activeAlerts().length'),alerts);
  run("setFanMode('SITE-001','auto')");
  assert.match(run('fanState(fleet()[0])'),/On · automatic/);
  assert.throws(()=>run("setFanMode('SITE-003','on')"),/fresh readings/);
  assert.throws(()=>run("setFanMode('SITE-001','invalid')"),/Choose/);
});

test('removing a site reconciles its alerts and scenario changes reset all management edits', () => {
  const { run,element }=app();
  run("removeManagedSite('SITE-001'); render()");
  assert.equal(run('fleet().length'),239);
  assert.equal(run("activeAlerts().some(e=>e.siteId==='SITE-001')"),false);
  assert.equal(run('summarize(fleet()).counts.smoke'),0);
  run("addManagedSite('SITE-241','Test room','Northern'); saveThresholds('SITE-020',20,30,60); setFanMode('SITE-020','on')");
  element('scenario').value='fleet';element('scenario').dispatch('change');
  assert.equal(run('fleet().length'),240);
  assert.equal(run('management.settings.size'),0);
  assert.equal(run('management.removed.size'),0);
  assert.equal(run('management.added.length'),0);
});


test('sample humidity remains visible without generating conditions or alert series',()=>{
  const {run,element}=app();
  run("state.scenario='normal';management.added.push({id:'SITE-999',number:999,temperature:24,humidity:90,smoke:false,power:false,unknown:false,observedAt:SNAPSHOT});render()");
  assert.equal(run("conditionFor(fleet().find(s=>s.id==='SITE-999'))"),'normal');
  assert.equal(run("activeAlerts().filter(a=>a.siteId==='SITE-999').length"),0);
  assert.equal(run("abnormal({...fleet()[0],humidity:5},'humidity')"),false);
  assert.equal(run("'humidity' in chartSeries"),false);
  assert.match(element('parameters').innerHTML,/reporting humidity/);
});


test('sample management shows temperature only and retains stored humidity on save',()=>{
 const {run}=app();
 const html=run('managementMarkup(fleet()[19])');
 assert.match(html,/id="limit-temperature"/);
 assert.doesNotMatch(html,/limit-humidity|Humidity reference/);
 run("saveThresholds('SITE-020',29.5)");
 assert.equal(run("limitsFor(fleet()[19]).temperature"),29.5);
 assert.equal(run("limitsFor(fleet()[19]).humidityLow"),30);
 assert.equal(run("limitsFor(fleet()[19]).humidityHigh"),60);
});


test('sample manual override expires after five minutes without clearing an alarm',()=>{
 const {run}=app();
 run("globalThis.overrideClock=1000;Date.now=()=>overrideClock");
 const before=run("activeAlerts().filter(a=>a.siteId==='SITE-001').length");
 run("setFanMode('SITE-001','off');overrideClock=300999");
 assert.equal(run('fanMode(fleet()[0])'),'off');
 run('overrideClock=301000');assert.equal(run('fanMode(fleet()[0])'),'auto');
 assert.equal(run("activeAlerts().filter(a=>a.siteId==='SITE-001').length"),before);
});
