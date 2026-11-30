#!/usr/bin/env python3
"""Analyze NOC mosquitto_sub -F '%t %p' capture from Objective 3 bench.

Examples:
  python analyze_capture.py ramp.log --reference-slope 2
  python analyze_capture.py flat.log --reference-slope 0

One capture = one 60-minute experiment. No ground-truth claims without a
known reference temperature profile and verified physical timebase.
"""
import argparse
import json
import math
from collections import defaultdict

BASE = 'fyp/objective3/NODE001_P3_BENCH/'
DURATION_MIN = 60.0
N_EXPECTED = {'raw': 720, 'agg60': 60, 'agg300': 12}


def slope(points):
    n = len(points)
    if n < 2:
        return float('nan')
    xs = [t for t, _ in points]
    ys = [v for _, v in points]
    mx, my = sum(xs)/n, sum(ys)/n
    den = sum((x-mx)**2 for x in xs)
    return sum((x-mx)*(y-my) for x, y in points)/den if den else float('nan')


def mqtt_frame_bytes(topic, body):
    remaining = 2 + len(topic.encode('utf-8')) + len(body.encode('utf-8'))
    varint = 1
    while remaining >= 128:
        varint += 1
        remaining //= 128
    return 1 + varint + 2 + len(topic.encode('utf-8')) + len(body.encode('utf-8'))


def analyze(filename, ref_slope, duration_min):
    messages = defaultdict(list)
    invalid = 0
    with open(filename, encoding='utf-8') as fh:
        for line in fh:
            try:
                topic, body = line.rstrip('\n').split(' ', 1)
                if not topic.startswith(BASE):
                    continue
                mode = topic[len(BASE):]
                if mode not in N_EXPECTED:
                    continue
                r = json.loads(body)
                if r.get('node') != 'NODE001_P3_BENCH' or r.get('mode') != mode:
                    raise ValueError('wrong identity or mode')
                if mode == 'raw':
                    t = r['at_ms'] / 3600000.
                    y = float(r['temp'])
                else:
                    t = (r['start_ms'] + r['end_ms']) / 7200000.
                    y = float(r['t_avg'])
                messages[mode].append((t, y, len(body.encode('utf-8')),
                                       mqtt_frame_bytes(topic, body)))
            except (ValueError, KeyError, json.JSONDecodeError):
                invalid += 1
    print(f'Capture: {filename}; expected duration: {duration_min:g} min; invalid lines: {invalid}')
    print('mode    received/expected  payload B/min  MQTT frame B/min  slope C/hour  classified  complete')
    verdicts = []
    for mode in N_EXPECTED:
        items = messages[mode]
        points = [(x, y) for x, y, _, _ in items]
        actual_slope = slope(points)
        # Treat >= +1.5 C/h as evidence of the intended +2 C/h rise.
        detected = bool(math.isfinite(actual_slope) and actual_slope >= 1.5)
        expected_detect = ref_slope >= 1.5
        correct = detected == expected_detect
        complete = len(items) == N_EXPECTED[mode]
        verdicts.append(correct and complete)
        print(f'{mode:6} {len(items):3}/{N_EXPECTED[mode]:<3} '
              f'{sum(p for _,_,p,_ in items)/duration_min:13.2f} '
              f'{sum(w for _,_,_,w in items)/duration_min:17.2f} '
              f'{actual_slope:13.4f} {str(correct):>10} {str(complete):>9}')
    if invalid:
        print('WARNING: ignored malformed lines. Inspect NOC capture before citing.')
    print('Trial valid across all 3 streams:', 'YES' if all(verdicts) and invalid == 0 else 'NO')
    print('MQTT frame bytes exclude TCP/IP/Wi-Fi overhead, other system traffic and retransmissions.')
    print('One ramp and one flat run do not establish >=95% detection accuracy.')


if __name__ == '__main__':
    ap = argparse.ArgumentParser()
    ap.add_argument('capture', help='NOC capture saved by mosquitto_sub -F "%t %p"')
    ap.add_argument('--reference-slope', type=float, required=True,
                    help='known reference C/hour: e.g. 2 for synthetic ramp, 0 for flat')
    ap.add_argument('--minutes', type=float, default=DURATION_MIN)
    args = ap.parse_args()
    analyze(args.capture, args.reference_slope, args.minutes)
