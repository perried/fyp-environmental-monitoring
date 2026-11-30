# EMS environmental overview

## Connected dashboard (September 2026)

Run `python backend/server.py --seed` from the project root and open `http://127.0.0.1:8765/`. The original dashboard layout and sidebar now use saved data. Add/edit a site through Remote Sites; open its existing details page to save temperature/humidity limits or deactivate/reactivate the site. Alert acknowledgment persists across reloads. Evaluation remains in the same sidebar; Trends displays actual stored sensor history. Event history is now in each site’s Site events panel; old #events and #devices links open Remote Sites. The dashboard no longer exposes device registration/editing. Setup is in [backend/README.md](../backend/README.md), contracts in [backend/API.md](../backend/API.md).

`index.html` and `dashboard.css` are the shared interface. `app.js` always loads `live.js`. Run `python backend/sample_data.py` once to store the 240-site sample fleet, then start the backend. Sample edits persist through the same APIs as other inventory. The sample badge and footer identify the fixed snapshot; Trends labels stored sample history. `?sample=1` no longer enables a separate simulator. Static hosting cannot serve database data. The old database page redirects to the dashboard.

No operational thresholds or readings are invented. A newly registered site remains unknown until its enabled nodes/sensors report and its temperature/humidity limits are configured. Each condition requires fresh coverage across all enabled site nodes/sensors of that type. Known hazards remain visible even if another condition is missing. The overview fleet summary places known abnormal sites in the abnormal group; remaining incomplete sites are unknown, keeping totals disjoint. Per-condition coverage is labelled on each card. Multi-node room readings show the worst applicable observation; the sensor table exposes individual readings and timestamps.

The overview shows two distinct **Room in focus** cards in a vertical stack. The first follows the selected alert (or the highest-priority room automatically); the second shows another room, prioritizing unresolved alerts, abnormal or incomplete conditions, then live/enabled sites. Each card retains independent readings, severity, connection status, freshness and an Open site link. With fewer than two sites, the second card shows an empty state. Use Trends for measured raw/60s/300s sensor values and exact-value tables. Fan buttons remain visibly unavailable until a real command service exists. Saving limits configures the NOC and persists node rules but does not deploy firmware or resolve alerts.

The connected page refreshes every 30 seconds, pausing while dialogs, inputs, unsaved threshold edits or the Trends page are active. Server failure marks current readings unknown and prevents writes. Manual Refresh retries. Metadata and all unresolved alerts have no 500-row cap; operator inventories/alerts retain existing pagination. Event/evaluation tables show their latest 500 records with coverage labels.

Checks: `node --check frontend/app.js`, `node --check frontend/live.js`, and `node --test frontend/tests/live.test.cjs frontend/tests/workspace.test.cjs`. Eleven connected behavior tests and ten existing sample tests pass. Browser access was unavailable, so actual desktop/mobile rendering and keyboard focus remain unverified. The application requires the Python server.

## Archived simulator notes

The notes below describe the earlier unserved `dashboard.js` / `workspace.js` prototype. Its scenario switching and in-memory edits no longer apply to the database-backed application.

The main sample dashboard answers: which environmental problems exist across the fleet, which need immediate attention, and whether the current readings can be trusted.

## Scope and layout

- Four summary cards count reporting sites with high temperature, abnormal humidity, smoke, and mains loss.
- A compact fleet summary separates sites within limits, sites with abnormal conditions, and sites with unknown/stale readings.
- The three highest-priority alerts remain visible, with totals for all severities and explicit coverage (for example, “Top 3 of 24 alerts”). If more than three emergencies exist, the coverage text also identifies the additional emergencies.
- One compact room card follows the selected alert. It contains the four environmental readings, the reason for attention, and observation freshness.
- A fleet chart shows all four affected-site counts together (temperature, humidity, smoke and mains loss) on one shared count axis. Distinct colors, line patterns, and a labelled legend with current counts identify each series. Only the time range can be changed; there is no parameter selector. It does not mix raw units or average temperatures across rooms.
- A secondary dialog supports review and acknowledgment of all active alerts and selection of a room into focus.

The sidebar now links to the overview, Alerts (`#alerts`), Remote Sites (`#sites`), and the overview trend section. Site details use `#sites/SITE-001` style links. These routes support reloads and browser back/forward without a server router. The overview's compact alert dialog remains available.

Alerts provides severity totals, an unacknowledged count, combined search/severity/condition/review filters, ten-row pagination, acknowledgment, and individual alert details. Details separate detection time, NOC receipt time, transport priority and operator review. Remote Sites provides fleet counts, combined search/region/condition filters, twelve-row pagination and links to each equipment room. Site details show the four environmental conditions, monitoring-node battery voltage/current, local fan relay state, reporting/storage visibility, two temperature sensors, and active site alerts. All views use the same fleet and alert records.

Region administration, per-room historical readings and live integrations are not implemented. Fan controls now change the simulated relay mode; no remote hardware commands are sent. The existing fleet trend remains available through Trends.

The compact desktop target remains a 1280×720 or larger content viewport at 100% zoom. Main panels have no nested scrolling or content clipping. Smaller viewports and increased zoom reflow naturally. The full alert-review dialog can scroll independently because it is a secondary interaction, not the overview. Desktop/mobile rendering still needs visual verification; the connected browser is unavailable.

## Run and check

Dashboard emphasis: a positive current smoke count gives the smoke card a slow red background pulse (2.4 seconds), replacing the heavy top border. Reduced-motion preferences show a steady red tint. Other active condition cards and status badges use orange for Critical and amber for Warning/Unknown; healthy totals use green. Zero-count condition cards use a soft green background with dark green labels and counts when at least one site exists and all sites are reporting; they remain neutral when any readings are unknown or the fleet is empty and all status text remains visible. Shared status badges also carry these colors into Alerts and Remote Sites.

After this styling update, both JavaScript syntax checks and all ten existing behavior tests pass. Browser discovery returned no connected browsers, so the animation and desktop/mobile appearance still need visual verification.

From the project root:

```powershell
python -m http.server 8765 --bind 127.0.0.1
```

Open `http://127.0.0.1:8765/frontend/` or open `frontend/index.html` directly. No build or package installation is required. Fonts and icons load from Google Fonts; text fonts have system fallbacks.

```powershell
node --check frontend/dashboard.js
node --check frontend/workspace.js
node --test frontend/tests/workspace.test.cjs
```

Completed checks: syntax, summary reconciliation, severity ordering, the three-alert display cap, 48 combinations of scenario/parameter/time range, trend endpoints against summary counts, unknown readings, retained unresolved hazards, alert-to-room selection, full alert review, and acknowledgment without clearing the condition. Behavioral checks ran in Node with a mocked DOM and canvas. They do not verify visual layout, real focus behavior or hardware.

Manual browser checks still needed: inspect 1280×720 and 1366×768 viewports, all four sample scenarios, Inspect buttons, chart controls, full alert dialog/acknowledgment, Escape and keyboard focus, and mobile/zoom reflow. No viewport-fit claim has been visually verified.

The Alerts/Remote Sites extension passes six dependency-free Node behavior tests covering all four scenarios, fleet reconciliation, retained stale hazards, combined filters, pagination bounds, acknowledgment without clearance, detail routes, missing sites, delayed-delivery details and scenario reset. These execute both scripts with a minimal DOM stub. A browser inventory returned no browsers and creating an in-app browser reported `Browser is not available: iab`; therefore desktop/mobile screenshots and real keyboard/focus behavior remain unverified. Check the new pages at 1280×720 and 390×844, including search/reset, pagination, acknowledgment under the unacknowledged filter, alert dialogs/Escape, site links, back/forward, and the mobile sidebar.

## Proposal traceability for Alerts and Remote Sites

Read the complete 35-page `project docs/08_CEMS_for_Tele_Equipment.pdf` before implementing these pages. Relevant requirements are:

| Proposal sections | Page content |
| --- | --- |
| §5.2, §7.6, §8.2: centralized multi-site monitoring | Inventory and site-level environmental readings, linked to the alert queue |
| §7.6, §8.3.4: Warning/Critical classification (supervisor revision; supersedes proposal vocabulary) | Severity filters, two sensor readings and an explicit absence of firmware validation evidence |
| §8.3.1: independent battery backup and current measurement | Monitoring-node supply, battery voltage and current draw; runtime remains unavailable |
| §8.3.2: priority-based store-and-forward and local response | Separate detected/received times, transport priority, replay example, last-known link/storage observations and fan relay state |

UI assumptions: region assignments, the acknowledgment workflow, pagination sizes, secondary-sensor offsets, battery/current values and a two-minute replay delay on SITE-006 are illustrative fixtures. SITE-001 is Southern, SITE-002 Central and SITE-003 Northern, repeating through the sample fleet; these are not real deployments. Diagnostics have the same observation timestamp as the parent site. Unknown sites show last-known readings, with current queue depth explicitly unknown. No unreceived alerts are invented for unreachable nodes.

The proposal's §8.3.4 default 60-second sustained threshold and its 30-second hazard-detection target need reconciliation during firmware design. This UI does not implement either timing rule or claim acceptance-test performance. The proposal describes a planned server stack; these static pages do not establish or integrate it.

## Sample data and count semantics

The dropdown provides a 240-site fleet with incidents, a healthy 240-site fleet, a fleet with a larger link outage, and a two-site demonstration. Every record, alert and trend is **simulated**. The two physical prototype nodes do not define the production UI's capacity. No live telemetry or API integration is present.

The fixed snapshot is 8 September 2026 at 10:30 CAT (`2026-09-08T10:30:00+02:00`). Stale sites last reported at 10:25 CAT. Freshness is a scenario fixture, not an established production timeout policy.

The 32 °C upper temperature threshold and 30–60% RH range are illustrative assumptions. Severity follows the revised Warning/Critical vocabulary: smoke is Critical, high temperature and mains loss are Critical, stale reporting is Warning and humidity is display-only in these sample scenarios. These mappings do not implement or validate firmware alarm filtering.

A site can contribute to several parameter counts but only once to the abnormal-site total. Unknown sites are excluded from current condition counts and are never counted as normal. Their previously reported hazards remain in the active alert queue as unresolved. Historical charts count events only while a site was reporting; a drop can therefore indicate lost reporting rather than recovery, which the chart explicitly explains. Each chart's current endpoint equals its corresponding summary count.

Acknowledgment is held in memory and resets when the scenario changes or the page reloads. It never removes an active condition. The normal scenario leaves the room-in-focus area empty instead of displaying an arbitrary healthy site.

No telemetry/API contract is introduced. A future live integration requires an explicit contract for site identifiers, readings and units, observation/receipt timestamps, per-parameter validity, configured thresholds, alert lifecycle, and loading/error/staleness behavior.


## Site management controls

Remote Sites now includes **Add site**. Enter a unique `SITE-` identifier with 3?6 digits, a room name and a region. New sites have no readings and are counted as unknown, with an awaiting-first-report alert. **Load sample readings** on their detail page supplies a clearly simulated 24 ?C, 45% RH, no-smoke, mains-present snapshot for exercising the controls.

Each site detail page includes **Manage site**:

- **Remove site** opens a confirmation showing the site's active-alert count. Removal excludes the site and its alerts from all sample views; it does not resolve hazards or shut down a node.
- **Automatic / Turn on / Turn off** selects the simulated fan relay mode. Automatic follows the site's high-temperature threshold. Manual mode remains selected until changed or the session resets; it does not alter environmental readings or clear alerts. Fan controls reject stale sites and sites awaiting their first report.
- **Save thresholds** sets the site's upper temperature limit (?C) and lower/upper humidity limits (% RH). The UI accepts ?40 to 80 ?C and 0?100% RH with the lower humidity limit strictly below the upper. These are prototype input bounds, not approved operating limits. Temperature must exceed its limit; humidity must fall outside its range. Smoke and mains detection are unchanged. Stale-site threshold edits are rejected so previously reported hazards remain unresolved.

Threshold changes recalculate sample counts, alert descriptions, and synthetic trends using the new limits. This is a fixture reclassification, not an event history or proof of physical recovery. New sites can have thresholds configured before loading sample readings. Defaults remain 32 ?C and 30?60% RH.

All management edits are held in memory and reset on reload or dataset change. No backend persistence, device command transport, physical actuator feedback or telemetry contract is introduced. User-entered room names are escaped before display; IDs and regions are validated. Validation errors stay in the form without mutation.

Validation: both JavaScript syntax checks and all ten Node behavior tests pass, including unknown-site registration, duplicate/invalid IDs, escaped room names, threshold range checks, stale-site rejection, fan overrides, removal/count reconciliation and management reset. Browser discovery still reports no connected browsers; desktop/mobile layout and real keyboard interactions remain unverified.
# Site connectivity

The connected overview shows **sites live**, rather than the number of registered sites. A site counts once when at least one enabled node has a receipt within `stale_seconds`; multiple nodes at one site do not increase the site count. Offline/awaiting sites and stored sample sites appear separately. The three condition totals partition live sites, and the four condition cards include only known, classified observations from live sites. Unresolved historical alarms remain visible in Priority alerts and the Room in focus cards. An API outage sets live counts to zero and labels device connectivity unknown. Polling runs every 2 seconds; a disconnected node remains live for up to `node_offline_seconds` (default 15 seconds) after its last received message, then changes on the next poll (normally within another 2 seconds). Sensor freshness remains independently controlled by `stale_seconds` (default 180 seconds).

Verification: `node --check frontend/live.js` and `node --test frontend/tests/*.test.cjs` (33 tests), including live/offline count changes, stale retained power alarms, reconnection, partial site coverage, samples and API loss. These automated cases simulate connectivity changes; they are not a physical disconnect test.

Remote Sites, site details and Room in Focus show connection status separately
from environmental conditions. `Live` means all enabled nodes have a recent
`last_seen` receipt timestamp; `Partly live` means only some do. Heartbeats and
other accepted messages update this timestamp, independently of sensor validity.
After `node_offline_seconds` (default 15 seconds) without messages, a node is offline. Heartbeats count as messages; the separate 180-second sensor freshness window accommodates 60-second aggregated telemetry.
The visible page checks for new telemetry every 2 seconds and reconnects automatically
after API failures. Site readings, connectivity and alerts keep updating while
thresholds are being edited; unsaved inputs and focus are preserved. Background
checks pause in hidden tabs and resume immediately when the tab becomes visible.
Focused list filters and the Trends query/results are preserved until the user
changes them or uses Refresh. The ESP32 currently publishes every 5 seconds, so
values change when a new report arrives; stored sample snapshots remain fixed.
This is recent-message liveness, not a direct Wi-Fi/socket probe.
Never-seen nodes show Awaiting connection; disconnected dashboard APIs show
Unknown; sample sites show Sample and disabled sites show Inactive.

## Independent room validation (October 2026)

Physical nodes now use one DHT11 and one MQ-2 in each separate room. The
connected site view explains temporal validation, retains disabled second
channels for history, and no longer offers a cross-check group in sensor forms.
Current observations are separate from firmware-confirmed alerts; the UI does
not infer elapsed confirmation timers. Evaluation records from earlier sample
methods remain explicitly historical. Saved dashboard thresholds still do not
change firmware settings.

Checks: `node --check frontend/live.js` and
`node --test frontend/tests/*.test.cjs`. Browser tooling reported no connected
browsers; desktop/mobile appearance and interaction could not be verified.

## Objective 2 (19 November 2026)

The existing alert queue/detail panels display LittleFS-replayed events from normal APIs. Detection time and NOC receipt time stay separate; when clock_quality is unknown, detection time/delay are explicitly unknown and device uptime is shown. Synthetic events have a SIMULATED label. Identical retries deduplicate in the backend. Existing reporting/stale indicators and local sensor data views are retained. The updated detail panel was inspected at 1280×800 and 390×844 (375 px usable document width with scrollbar); no horizontal document overflow was observed. See ../node/OBJECTIVE2.md for setup and current test evidence.

Site details combine alerts, actuator actions and link transitions in **Site events**. Unresolved alerts stay visible above the timeline, including Acknowledge and Clear actions. Timeline filters (All / Alerts / Actuation / Connectivity) and 20-event pagination persist through polling. Alert detection and closure are separate timeline entries; manual clearance is labelled distinctly. Events use observed time, or explicitly labelled receipt time when device UTC is unknown. Only events included in the API snapshot are shown; older resolved, actuator and link history may be limited.


### Humidity display-only policy (22 November 2026)

Humidity remains visible in room focus, site readings and sensor-value trends.
High, low, stale or missing humidity never creates a dashboard alert, contributes
to Abnormal/Unknown site health, or enters the condition chart. The overview
humidity card counts sites reporting humidity rather than threshold violations.
Operational alert lists, counts, filters and site-event timelines exclude humidity
alert records, including legacy records received from the deployed firmware.
Temperature, smoke, power and connectivity rules retain their existing behavior.

This is a dashboard display policy and needs a page refresh, not a firmware flash
or backend restart. Firmware may still send its existing humidity envelopes; the
backend retains and acknowledges these for compatibility and reliable queue drain.
No records are cleared/deleted and no threshold, calibration, actuator or delivery
mechanism changes. Humidity range fields are not exposed in Manage site. Temperature saves preserve their existing backend values for protocol compatibility.

Validation: `node --test frontend/tests/*.test.cjs` (43 tests), including high/low,
missing/stale humidity, retained legacy records and unaffected power alerts.

Temperature cooling Warning is supported as described in ../TEMPERATURE-RECOVERY.md; its active heat latch keeps cooling on until full recovery.

Manage site cleanup: both live and sample threshold forms show only the temperature input. Their save handlers preserve existing humidity values; no sensor threshold or device setting was changed by removing the controls. Validation includes the temperature-only payload and preserved nondefault humidity values.

The temperature-only Manage site form was also checked in the running browser at desktop and 390×844 mobile width. Both displayed one temperature input and no humidity reference inputs. Screenshot: tests/humidity-controls-desktop.png. No live setting was submitted during these checks.


## Five-minute controls and manual smoke reset

Current policy: [MANUAL-OVERRIDES-SMOKE.md](../MANUAL-OVERRIDES-SMOKE.md). Manual fan/buzzer
ON/OFF lasts 300 seconds and leaves alerts unchanged. MQ-2 alarms remain latched
until explicit device-confirmed reset; the dashboard distinguishes Silence (5 min)
from Clear smoke alarm & stop buzzer. Migration 011 adds reset tracking; the
clear API returns `clear_pending: true` while waiting for device confirmation.
See the policy for topic fields, UTC timestamps, identifiers, errors and validation.
