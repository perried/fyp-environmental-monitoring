---
name: EMS
colors:
  surface: '#fcf8fa'
  surface-dim: '#dcd9db'
  surface-bright: '#fcf8fa'
  surface-container-lowest: '#ffffff'
  surface-container-low: '#f6f3f4'
  surface-container: '#f0edee'
  surface-container-high: '#eae7e9'
  surface-container-highest: '#e5e2e3'
  on-surface: '#1b1b1d'
  on-surface-variant: '#45464c'
  inverse-surface: '#303031'
  inverse-on-surface: '#f3f0f1'
  outline: '#76777d'
  outline-variant: '#c6c6cd'
  surface-tint: '#575e70'
  primary: '#000000'
  on-primary: '#ffffff'
  primary-container: '#141b2b'
  on-primary-container: '#7d8497'
  inverse-primary: '#c0c6db'
  secondary: '#585f6c'
  on-secondary: '#ffffff'
  secondary-container: '#dce2f3'
  on-secondary-container: '#5e6572'
  tertiary: '#000000'
  on-tertiary: '#ffffff'
  tertiary-container: '#261906'
  on-tertiary-container: '#968065'
  error: '#ba1a1a'
  on-error: '#ffffff'
  error-container: '#ffdad6'
  on-error-container: '#93000a'
  primary-fixed: '#dce2f7'
  primary-fixed-dim: '#c0c6db'
  on-primary-fixed: '#141b2b'
  on-primary-fixed-variant: '#404758'
  secondary-fixed: '#dce2f3'
  secondary-fixed-dim: '#c0c7d6'
  on-secondary-fixed: '#151c27'
  on-secondary-fixed-variant: '#404754'
  tertiary-fixed: '#f9debf'
  tertiary-fixed-dim: '#dcc2a4'
  on-tertiary-fixed: '#261906'
  on-tertiary-fixed-variant: '#55442d'
  background: '#fcf8fa'
  on-background: '#1b1b1d'
  surface-variant: '#e5e2e3'
  surface-main: '#F9FAFB'
  surface-card: '#FFFFFF'
  border-subtle: '#E5E7EB'
  border-muted: '#D1D5DB'
  status-critical: '#b91c1c'
  status-warning: '#854d0e'
  status-normal: '#166534'
typography:
  headline-lg:
    fontFamily: Inter
    fontSize: 24px
    fontWeight: '600'
    lineHeight: 32px
    letterSpacing: -0.02em
  headline-md:
    fontFamily: Inter
    fontSize: 20px
    fontWeight: '600'
    lineHeight: 28px
    letterSpacing: -0.01em
  headline-sm:
    fontFamily: Inter
    fontSize: 16px
    fontWeight: '600'
    lineHeight: 24px
  body-lg:
    fontFamily: Inter
    fontSize: 16px
    fontWeight: '400'
    lineHeight: 24px
  body-md:
    fontFamily: Inter
    fontSize: 14px
    fontWeight: '400'
    lineHeight: 20px
  body-sm:
    fontFamily: Inter
    fontSize: 12px
    fontWeight: '400'
    lineHeight: 16px
  label-md:
    fontFamily: Inter
    fontSize: 12px
    fontWeight: '600'
    lineHeight: 16px
    letterSpacing: 0.05em
  mono-data:
    fontFamily: JetBrains Mono
    fontSize: 13px
    fontWeight: '500'
    lineHeight: 18px
rounded:
  sm: 0.25rem
  DEFAULT: 0.5rem
  md: 0.75rem
  lg: 1rem
  xl: 1.5rem
  full: 9999px
spacing:
  grid-columns: '12'
  gutter: 1rem
  margin: 1.5rem
  container-max: 1600px
  stack-sm: 0.5rem
  stack-md: 1rem
  stack-lg: 1.5rem
---

## Brand & Style

### Connected dashboard extension

The connected overview headline counts enabled device sites with at least one node reporting within `node_offline_seconds` (default 15 seconds) as **sites live**. Show offline/awaiting sites separately (connection unknown when the API is unreachable), and label stored sample sites separately. Within-limits, abnormal and unknown/incomplete totals partition live sites; abnormal requires a currently known, classified abnormal parameter. Condition cards likewise count current live observations only. Retain unresolved alerts from offline sites in the priority queue and alert-history chart; lost reporting does not confirm recovery. Partly live sites still require complete sensor coverage to count as within limits.

Keep `index.html` and this design system as the sole dashboard shell. Connected operation uses the original four condition cards, Priority alerts, Room in Focus, Remote Sites and Alerts layouts. Keep Evaluation within the existing sidebar; Trends shows real sensor history. Event history is available within each site’s Site events panel; the former #events and #devices routes redirect to Remote Sites. Device registration/editing is not exposed in the dashboard. Site settings remain on the existing site detail page. Do not introduce a second database administration dashboard.

The header identifies connection state and provides Refresh and a labelled stored-sample badge. Connected pages contain stored observations only. Sample fixtures use their fixed, labelled snapshot time and persist edits through the same APIs. Missing readings/limits remain unknown. Per-condition cards describe their coverage; a known hazard takes precedence in the disjoint site summary even if another condition is incomplete. The overview contains two stacked Room in focus cards for distinct sites; the second replaces the compact alert-history chart. Trends contains measured sensor values. This supersedes the synthetic chart/data semantics below for connected mode only. Preserve the original semantic colors, typography, menu behavior, spacing and responsive layouts. Disabled fan controls explain the missing hardware command connection.
This design system is engineered for Network Operations Centers (NOC) where cognitive load reduction and rapid data processing are paramount. The brand personality is clinical, objective, and authoritative. It utilizes a **Minimalist / Low-Fidelity** aesthetic to ensure that the user's focus remains entirely on the environmental data and system health rather than the interface itself. 

The visual narrative is "System as Data," prioritizing structural integrity and high information density. By stripping away decorative elements and vibrant brand colors, the interface communicates a sense of serious, 24/7 reliability. The aesthetic mimics architectural blueprints or technical diagrams—intentional, precise, and utilitarian.

## Colors
The interface uses neutral surfaces with semantic status colors for emphasis. The overview chart uses a separate series palette: show the three alarm conditions together using temperature amber (#b45309), smoke rose (#be123c), and mains-loss purple (#6d28d9). Include a labelled legend with current affected-site counts and distinct line patterns as an additional cue. The only chart selector is the time range. These colors identify series, not alert severity.
- **Primary Color:** Dark Charcoal (#111827) is reserved for primary text and high-priority UI triggers.
- **Secondary Color:** Medium Gray (#6B7280) handles secondary metadata and iconography.
- **Surface Strategy:** The background uses a very light cool gray (#F9FAFB) to differentiate the canvas from the white (#FFFFFF) component cards.
- **Status Representation:** Critical uses red (#b91c1c), Warning and Unknown amber (#854d0e), and healthy totals green (#166534). Keep explicit labels alongside color. Use light tinted surfaces and dark status text; Critical alert badges use white text on red. Zero-count condition cards use a soft green background with dark green labels and counts when at least one site exists and all sites are reporting; they remain neutral when any readings are unknown or the fleet is empty. Only the smoke card with a positive current detection count pulses between pale red backgrounds over 2.4 seconds; reduced-motion users receive a steady red tint. Acknowledgment does not stop the pulse while smoke remains detected.

The Room in Focus panel uses red (#b91c1c) for only its outer border while the selected room has an unresolved Critical alert, including acknowledged or stale Critical alerts. Internal dividers stay neutral gray. Restore the neutral outer border when selecting a room without a Critical alert or when no room is selected. Color each current reading and its unit by that parameter's own severity: red for Critical, amber for Warning, and green for normal. Unknown current readings use amber; last-known notes remain neutral and explicitly labelled. Labels and explanatory notes remain visible alongside the colored values.

## Typography
The system uses **Inter** for all UI elements to ensure maximum legibility at small sizes, typical of data-heavy enterprise dashboards. 
- **Hierarchy:** Strict weight distribution differentiates interactive elements from static labels. 
- **Data Display:** For sensor readings and coordinates, a secondary monospaced font (JetBrains Mono) is introduced to ensure numerical alignment and rapid scanning.
- **Scale:** Font sizes are kept conservative (12px to 24px) to maintain high information density on standard 1080p and 1440p NOC displays.

## Layout & Spacing
### Alerts and Remote Sites extension

The dedicated Alerts and Remote Sites routes share the overview sidebar, header, sample scenario selector and footer. These pages scroll naturally with the document; the overview's compact viewport target does not constrain an inventory. Use summary cards derived from records, labelled filters and a bordered semantic table with explicit pagination. At widths below 900px, table rows reflow into two-column records with visible field labels. At mobile widths, filters reflow to two columns with full-width search. Site detail panels use two columns on desktop and one on smaller screens.

Keep severity separate from review status and delivery priority. Acknowledgment never implies recovery. Unknown site conditions and last-known observations must be labelled explicitly in both inventory and detail views. Details show sample battery, local actuation and sensor diagnostics. The Manage site panel includes fan mode buttons, labelled threshold inputs and a site-removal confirmation. Add site uses a labelled dialog. These controls change the sample session and must not imply that a hardware command has been sent or firmware validation has passed. Keep simulator scope and reset behavior visible.

### Equipment room overview revision

The main dashboard prioritizes environmental conditions across a fleet of any size. Four cards summarize reporting sites with high temperature, humidity readings available, smoke detection and mains loss. Humidity is display-only: its card counts reporting sites, its readings use neutral text and a Display only note, and it never affects site health, unknown-condition counts, active alerts or condition charts. Humidity remains available in sensor-value trends. Stored humidity alert envelopes are retained as history in the backend but excluded from dashboard alert views. Keep a separate, prominent count of sites with unknown conditions. Parameter counts may overlap; the abnormal-site total must count distinct sites.

Show the top three alerts in severity order, with total counts and explicit coverage of additional alerts. Keep two stacked compact room cards: the selected priority room and the next distinct priority room, each with four environmental readings, reason for attention and freshness. When no other room exists, show an explicit empty state. A secondary dialog supports review of additional alerts. Room inventory, search, pagination, battery/fan details and sensor diagnostics belong on dedicated Remote Sites/site-detail pages, not this overview. No such pages are introduced by this revision.

The two physical nodes constrain only the demonstration hardware. Use clearly labelled sample fleets to demonstrate scale, with consistent counts derived from the same records and alerts. Stale sites must not count as normal, and previously reported hazards remain unresolved until recovery is confirmed.

For this overview, the sidebar is 208px on desktop (176px on narrower desktop layouts). Use the viewport height for desktop layout, without nested scroll panes or overflow clipping in the main panels. The compact desktop target is 1280×720 CSS pixels at 100% zoom; rendered fit remains to be verified. Reflow and allow scrolling on smaller viewports or increased zoom rather than making data inaccessible. Always distinguish current values, last-known observations, unknown conditions, and sample data. Use the semantic status palette above; severity also has explicit text labels.

The following original conventions apply unless superseded by the overview revision above.

This design system utilizes a **Fixed-Fluid Hybrid Grid**. The sidebar is fixed at 240px, while the main content area uses a 12-column fluid grid.
- **Rhythm:** A 4px/8px base unit system governs all padding and margins. 
- **Density:** High-density layouts are preferred. Padding inside cards is restricted to 1rem (16px) to allow more data visualization on screen.
- **Breakpoints:**
  - **Desktop (Default):** 12 columns, 24px margins.
  - **Tablet:** 6 columns, 16px margins, sidebar collapses to icons.
  - **Mobile:** 4 columns, 12px margins, sidebar becomes a bottom navigation bar or hamburger menu.

## Elevation & Depth
In alignment with the wireframe aesthetic, depth is communicated through **Low-Contrast Outlines** rather than shadows. 
- **Tiers:** 
  - **Level 0 (Background):** #F9FAFB.
  - **Level 1 (Cards/Panels):** White background with a 1px solid border (#E5E7EB).
  - **Level 2 (Modals/Pop-overs):** White background with a 1px solid border (#D1D5DB) and a subtle 4px blur shadow to indicate focus.
- **Interaction:** Hover states on interactive rows or cards are indicated by a slight shift in background color to #F3F4F6 rather than a "lift" effect.

## Shapes
The shape language is "Soft-Technical." A consistent 8px (0.5rem) corner radius is applied to cards, buttons, and input fields. This softened geometry prevents the UI from feeling overly aggressive or dated while maintaining the precision of a modern enterprise application. Data-heavy tables and interior grid dividers remain sharp (0px) to maximize horizontal space.

## Components
- **KPI Cards:** Large numeral values in `headline-lg`. A subtle border surrounds the entire card. Use tinted surfaces and colored labels/counts for active conditions, without a heavy status border. Smoke detection uses the slow red background pulse described above.
- **Buttons:** 
  - *Primary:* Solid #111827 with white text.
  - *Secondary:* White background, #E5E7EB border, #111827 text.
- **Data Tables:** Zebra striping is avoided. Instead, use thin #E5E7EB horizontal borders. Header cells use `label-md` with a subtle gray background.
- **Sensor Inputs:** Fields use an 8px radius with 1px border. Focus state is a 2px solid #111827 outline.
- **Status Chips:** Small, pill-shaped indicators using `body-sm`, explicit status labels and the semantic status palette. Unknown retains a dashed border as an additional cue.
- **Charts:** Line charts should use 2px stroke widths. Fill areas under the lines with a 5% opacity version of the stroke color. Grid lines within charts must be #F3F4F6.

### Site events

Site detail uses one Site events panel for alerts, actuator actions and connectivity transitions. Keep unresolved alerts above the timeline with severity, review state, Acknowledge and Clear actions; filters never hide unresolved hazards. Show a newest-first timeline with All, Alerts, Actuation and Connectivity buttons and 20 events per page. Preserve filter/page during polling. Unknown device UTC uses explicitly labelled receipt time for ordering; manual clearance remains distinct from recovery. Label history coverage and device-report limitations.

Temperature processing evidence belongs in a native, collapsed-by-default **Temperature diagnostics** disclosure below the current readings. Keep measured/filtered values, algorithm state, alarm severity, fan output and observation times available on expansion, including empty and stale states. Preserve expansion during automatic polling.

Temperature recovery: status RECOVERING with active=true and severity WARNING uses amber, while cooling remains latched until full recovery. Diagnostics label it Cooling — recovery warning. A Critical report from another node takes precedence. See ../TEMPERATURE-RECOVERY.md.

Manage site exposes a single temperature-limit input and Save temperature limit action. Humidity has no editable threshold/reference controls. Preserve stored humidity fields internally for the existing backend contract. Keep the temperature input compact on desktop and full-width on mobile.


## Five-minute controls and manual smoke reset

Current policy: [MANUAL-OVERRIDES-SMOKE.md](../MANUAL-OVERRIDES-SMOKE.md). Manual fan/buzzer
ON/OFF lasts 300 seconds and leaves alerts unchanged. MQ-2 alarms remain latched
until explicit device-confirmed reset; the dashboard distinguishes Silence (5 min)
from Clear smoke alarm & stop buzzer. Migration 011 adds reset tracking; the
clear API returns `clear_pending: true` while waiting for device confirmation.
See the policy for topic fields, UTC timestamps, identifiers, errors and validation.
