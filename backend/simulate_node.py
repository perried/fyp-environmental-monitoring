"""Synthetic node producer using only the public HTTP API and Python stdlib."""
import argparse
from datetime import datetime, timezone
import json
import math
import sys
import time
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen
from uuid import uuid4

SITE = 'SIM-SITE-001'
NODE = 'SIM-NODE-001'
MARKER = 'CEMS synthetic node simulator v1'
SENSORS = {'TEMP01': 'temperature', 'TEMP02': 'temperature', 'HUM01': 'humidity',
           'SMK01': 'smoke', 'PWR01': 'power', 'BAT01': 'battery_voltage', 'CUR01': 'current'}
PHASES = ('normal', 'heat', 'normal', 'humidity', 'normal', 'smoke', 'normal', 'power')


class Client:
    def __init__(self, url):
        self.url = url.rstrip('/')

    def request(self, path, data=None):
        body = None if data is None else json.dumps(data, allow_nan=False).encode('utf-8')
        # Retry ingestion only: stable bytes/IDs make an uncertain commit safe to retry.
        attempts = 3 if path == '/api/ingest' else 1
        for attempt in range(attempts):
            try:
                request = Request(self.url + path, data=body,
                                  headers={'Content-Type': 'application/json'})
                with urlopen(request, timeout=10) as response:
                    return json.load(response)
            except HTTPError as exc:
                detail = exc.read().decode('utf-8', errors='replace')
                exc.close()
                if exc.code not in (502, 503, 504) or attempt == attempts - 1:
                    raise RuntimeError(f'{path}: HTTP {exc.code}: {detail}') from exc
            except (URLError, TimeoutError, OSError) as exc:
                if attempt == attempts - 1:
                    raise RuntimeError(f'Cannot reach {self.url}: {exc}. Start backend/server.py first.') from exc
            time.sleep(attempt + 1)


def register(client):
    snapshot = client.request('/api/snapshot')
    records = [('site', {'site_id': SITE, 'site_name': 'SIMULATED - Node test site',
                         'description': MARKER, 'location': 'Synthetic laptop test', 'region': 'Simulation'}),
               ('node', {'node_id': NODE, 'site_id': SITE, 'node_name': 'SIMULATED - ESP32',
                         'firmware_version': MARKER})]
    records += [('sensor', {'sensor_id': f'{NODE}-{suffix}', 'node_id': NODE,
                            'sensor_type': kind, 'model': MARKER,
                            **({'validation_group': 'TEMP_ROOM'} if kind == 'temperature' else {})})
                for suffix, kind in SENSORS.items()]
    missing = []
    # Validate every existing identity before creating anything; never adopt real inventory.
    for table, expected in records:
        key = table + '_id'
        existing = next((r for r in snapshot[table] if r[key] == expected[key]), None)
        if existing is None:
            missing.append((table, expected))
            continue
        checks = {'site': ('description',), 'node': ('site_id', 'firmware_version'),
                  'sensor': ('node_id', 'sensor_type', 'model')}[table]
        if (not existing['enabled'] or any(existing[k] != expected[k] for k in checks)
                or (table == 'site' and existing['data_source'] != 'device')):
            raise RuntimeError(f'{expected[key]} conflicts with simulator inventory or is disabled.')
    for table, record in missing:
        client.request('/api/records/' + table, record)
    if not any(r['site_id'] == SITE for r in snapshot['site_settings']):
        client.request(f'/api/sites/{SITE}/settings',
                       {'temperature': 32, 'humidity_low': 30, 'humidity_high': 60})


def readings(scenario, elapsed):
    wave = math.sin(elapsed / 12)
    temp = (37 if scenario == 'heat' else 24) + wave * .6
    return {'TEMP01': round(temp, 2), 'TEMP02': round(temp + .25, 2),
            'HUM01': round((75 if scenario == 'humidity' else 45) + wave * 2, 2),
            'SMK01': int(scenario == 'smoke'), 'PWR01': int(scenario != 'power'),
            'BAT01': round((3.85 if scenario == 'power' else 4.1) + wave * .02, 3),
            'CUR01': round((.28 if scenario == 'power' else .18) + wave * .01, 3)}


def hazards(values, settings):
    result = {}
    if max(values['TEMP01'], values['TEMP02']) > settings['temperature']:
        result['HIGH_TEMPERATURE'] = ('CRITICAL', 2, 'TEMP01')
    if values['HUM01'] > settings['humidity_high']:
        result['HIGH_HUMIDITY'] = ('WARNING', 2, 'HUM01')
    if values['HUM01'] < settings['humidity_low']:
        result['LOW_HUMIDITY'] = ('WARNING', 2, 'HUM01')
    if values['SMK01']:
        result['SMOKE'] = ('CRITICAL', 1, 'SMK01')
    if not values['PWR01']:
        result['POWER_LOSS'] = ('CRITICAL', 1, 'PWR01')
    return result


def envelope(kind, **fields):
    return {'message_id': 'SIM-M-' + uuid4().hex, 'node_id': NODE,
            'message_type': kind, 'event_time': datetime.now(timezone.utc).isoformat(),
            'priority': 3, **fields}


def tick(client, scenario, elapsed):
    snapshot = client.request('/api/snapshot')
    settings = next(r for r in snapshot['site_settings'] if r['site_id'] == SITE)
    values = readings(scenario, elapsed)
    for suffix, value in values.items():
        client.request('/api/ingest', envelope('telemetry', sensor_id=f'{NODE}-{suffix}',
                       sensor_type=SENSORS[suffix], aggregation_method='raw', value=value))
    desired = hazards(values, settings)
    active = [a for a in snapshot['alert'] if a['node_id'] == NODE
              and a['alert_id'].startswith('SIM-A-') and a['status'] != 'RESOLVED']
    for alert in active:
        if alert['alert_type'] not in desired and alert['alert_type'] != 'SMOKE':
            client.request('/api/ingest', envelope('resolution', alert_id=alert['alert_id'],
                                                  priority=alert['priority']))
    for kind, (severity, priority, suffix) in desired.items():
        if not any(a['alert_type'] == kind for a in active):
            client.request('/api/ingest', envelope('alert', alert_id='SIM-A-' + uuid4().hex,
                           alert_type=kind, severity=severity, priority=priority,
                           sensor_id=f'{NODE}-{suffix}',
                           message=f'SIMULATED: {kind}; synthetic demonstration, no hardware measurement.'))
    return values


def positive(value):
    number = float(value)
    if not math.isfinite(number) or number <= 0:
        raise argparse.ArgumentTypeError('must be a finite number greater than zero')
    return number


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--url', default='http://127.0.0.1:8765', help='Running backend URL')
    parser.add_argument('--scenario', choices=('cycle', 'normal', 'heat', 'humidity', 'smoke', 'power'), default='cycle')
    parser.add_argument('--interval', type=positive, default=5, help='Seconds between batches (default 5)')
    parser.add_argument('--phase-seconds', type=positive, default=60, help='Seconds per cycle phase (default 60)')
    parser.add_argument('--count', type=int, default=0, help='Number of batches; 0 runs until Ctrl+C')
    args = parser.parse_args(argv)
    if args.count < 0:
        parser.error('--count must be zero or positive')
    client = Client(args.url)
    try:
        register(client)
        print(f'SIMULATED data -> {client.url}/#sites/{SITE}', flush=True)
        print('Dashboard refreshes every 30s. Trends requires InfluxDB. Stop with Ctrl+C.', flush=True)
        start = time.monotonic()
        batches = 0
        while args.count == 0 or batches < args.count:
            elapsed = time.monotonic() - start
            scenario = PHASES[int(elapsed / args.phase_seconds) % len(PHASES)] if args.scenario == 'cycle' else args.scenario
            values = tick(client, scenario, elapsed)
            batches += 1
            print(f'{batches}: {scenario} | {values}', flush=True)
            if args.count == 0 or batches < args.count:
                time.sleep(args.interval)
    except KeyboardInterrupt:
        print('\nSimulator stopped. Stored data retained; readings will become stale.')
    except (RuntimeError, StopIteration) as exc:
        print(f'Simulator stopped: {exc or "Simulator settings are missing."}', file=sys.stderr)
        return 1
    return 0


if __name__ == '__main__':
    sys.exit(main())
