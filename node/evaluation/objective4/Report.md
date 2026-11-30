# Objective 4 replay results

Deterministic synthetic fixtures (seed 417), NOT physical evidence

Threshold: 27 °C. Median 5; confirmation 10 s; margin 2 °C; recovery 10 s.

| Metric | Baseline | Proposed |
|---|---:|---:|
| negative_windows | 160 | 160 |
| false_alarm_windows | 68 | 0 |
| false_discovery_percent | 93.6 | 0 |
| false_alarms | 468 | 0 |
| false_alarm_rate_percent | 42.5 | 0 |
| genuine_events | 40 | 40 |
| detected | 40 | 40 |
| missed | 0 | 0 |
| max_latency_seconds | 0 | 14 |
| mean_latency_seconds | 0 | 13.6 |
| switches | 1000 | 80 |
| switches_per_hour | 197.3684210526316 | 15.789473684210527 |
| accepted | false | true |

- false_alarm_rate: 100 * negative ground-truth windows containing >=1 false activation / all negative ground-truth windows. A window is a contiguous hazard=0 interval within a scenario.
- false_alarms: Alarm rising edges outside hazard=1 windows; recovery tails are not new activations.
- false_discovery: 100 * false rising edges / all rising edges.
- latency: Seconds from labelled genuine-event onset to first active alarm within the event; already active at onset has latency 0. Misses counted separately.
- switches: All rising and falling edges; aggregate frequency divides by observed duration, assuming a final 2-second sampling interval.

Synthetic results demonstrate these scenarios only; physical performance and population false-alarm rate remain unverified.
