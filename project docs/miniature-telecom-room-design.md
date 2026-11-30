# Miniature telecom equipment room — plywood construction design

Proposed demonstration model for CEMS. All dimensions are in millimetres.
This is a new mechanical design, not an existing project requirement or a tested enclosure.

## Design basis

- The project proposal describes temperature, humidity, smoke and power monitoring at two independent sites, with demonstration enclosures (08_CEMS_for_Tele_Equipment.pdf, pages 7 and 29).
- Current node/README.md describes one DHT22 per room, an MQ-2 with MCP3008, ESP32, fan relay, buzzer and PC817 low-voltage power sensing. These current hardware notes take precedence over older component assumptions for this layout.
- Build one room per node. Duplicate this design if demonstrating both sites; do not place two independent room nodes in one shared air space and describe them as separate rooms.
- Assumed material: nominal 6 mm plywood. Measure actual thickness before cutting. Fan assumed to be 80 mm square; verify the actual part. Equipment rack is a lightweight visual prop, not a standard 19-inch rack.

## Overall construction

External closed size: **500 W × 400 D × 400 H**. Internal clear size before cleats: **488 W × 388 D × 388 H** with exactly 6 mm plywood.

All four walls are solid plywood with no doors or viewing windows. Access is through the removable roof only. Walls stand on top of the base. Front and rear panels span the full width. Side panels fit between front and rear panels. The roof rests on the top edges, flush with the wall outline, and lifts off. Secure it with two small toggle catches for transport. Do not carry the model by its roof.

Use 12 × 12 mm timber cleats inside corners and at wall/base joints. Glue permanent joints; use small pre-drilled screws into cleats rather than into the thin plywood edges. Shorten/intercept cleats around vents and electronics. Fit a small handle on each side only if fastened into reinforcement blocks.

## Plywood cut list — one room

| Part | Quantity | Finished size | Notes |
|---|---:|---|---|
| Base | 1 | 500 × 400 | 6 mm plywood |
| Removable roof | 1 | 500 × 400 | 6 mm plywood; locating blocks underneath |
| Front wall | 1 | 500 × 388 | Air inlet cutout only |
| Rear wall | 1 | 500 × 388 | Fan and cable entries below |
| Left wall | 1 | 388 × 388 | Sensor wall |
| Right wall | 1 | 388 × 388 | Solid panel; no window |
| Electronics mounting board | 1 | 180 × 140 | Removable rear-wall carrier; insulating standoffs |
| Rack side panels | 2 | 250 × 120 | 6 mm plywood |
| Rack top and bottom | 2 | 138 × 120 | Fit between rack sides |
| Rack intermediate shelf | 1 | 138 × 110 | Fit between rack sides, at mid-height |

Rack finished envelope: **150 W × 120 D × 250 H**. Add lightweight painted card fronts to resemble telecom equipment; secure the rack to the floor with small brackets. Do not use it to carry heavy equipment.

Room shell uses 1.089088 m² of plywood; all listed plywood pieces total approximately 1.222588 m² before kerf and waste. Purchase allowance is about 1.6 m², but area alone does not guarantee a sheet layout. A nominal 1220 × 2440 sheet is ample: arrange the two 500 × 400 pieces across one 400-high band, the two 500 × 388 walls across a second 388-high band, and the two 388 × 388 sides across a third 388-high band; remaining height accommodates the small parts. Allow the actual saw kerf between parts. Two complete rooms require a new nesting plan.

If plywood thickness is t rather than 6: wall height = 400 − 2t, side-panel depth = 400 − 2t, internal width = 500 − 2t. Rack top/bottom width = 150 − 2t. Base and roof remain 500 × 400. Recheck openings and cleat clearances after changing thickness.

## Openings and positioning

Coordinates below are measured on the outside face of each loose wall panel before assembly. Horizontal coordinates start at its left edge when viewed from outside; vertical coordinates start at the bottom edge. The wall bottom will be 6 mm above the outside bottom of the assembled room.

| Panel | Feature | Position and size |
|---|---|---|
| Front | Air inlet | Left edge x=310, bottom z=40; 120 W × 60 H |
| Rear | Exhaust fan | Centre x=100, z=300 when viewed from rear, placing it on the room's right; hole and screw pattern from actual fan template |
| Rear | Cable entries | Nominal centres x=90 and x=130, z=55 when viewed from rear; drill to suit chosen grommets/connectors |

Fit the inlet with mesh and a removable cover frame. Fit guards on both accessible sides of the fan. An 80 mm fan describes its frame, not its exact blade opening or screw spacing: trace the actual fan before cutting.

No door hardware or glazing is required. Leave the front and side panels intact apart from the specified air inlet. All installation, observation and servicing use the lift-off roof.

## Interior layout

Use floor coordinates measured from the **inside front-left corner**, x to the right and y toward the rear; height h is above the finished floor. Clear floor is 488 × 388.

- Rack footprint: x=60…210, y=220…340. Height 250. This leaves approximately 48 mm behind the rack and a clear front floor area.
- Electronics carrier: on rear wall, x=270…450, h=70…210. This holds the ESP32, MCP3008 and relay/driver modules only if their measured footprints fit. Mount boards on insulating standoffs and leave terminals accessible. Keep the ESP32 antenna edge away from metal, relay wiring and the rack.
- DHT22: on left wall at approximately y=170, h=180; use a ventilated bracket. Keep it out of the direct inlet/fan stream and away from the MQ heater and power converters.
- MQ-2: on left wall toward the rear, approximately y=290, h=300, on a noncombustible bracket with clearance around its heated sensing element. Keep it accessible for observation. This location is for smoke demonstrations; it does not establish detection coverage for every gas.
- Exhaust fan: high on rear-right wall, above the electronics carrier. Confirm physical clearance from the roof cleats and fan guards.
- Buzzer: near front-right interior, audible through the inlet or its own small grille. Keep wiring out of the fan blades.
- Route wires in small clips along wall edges. Leave a service loop at removable connections; do not attach wiring to the roof.

Airflow concept: front low inlet → room and rack → rear high exhaust. Close the roof for comparative demonstrations. Actual cooling depends on fan flow, vent restriction, leakage and room heat load; no cooling performance is claimed from this design.

## Power and demonstrations

Keep mains adapters outside the plywood room. Bring only the required low-voltage DC connections through grommets with strain relief. Place a labelled switch in the monitored incoming DC supply outside the room for the power-loss demonstration; follow node/README.md's PC817 circuit rather than switching exposed mains.

Keep the monitoring node and communications powered independently during a power-loss demonstration. An external USB power bank may supply the ESP32 if compatible with the actual wiring; do not connect two 5 V outputs together. This enclosure does not design or verify battery charging or automatic switchover. Fit any future battery only in a suitable protected holder with a verified power arrangement, separated from the MQ heater.

Temperature demo: use gentle warm air from outside and monitor the response, keeping hot tools away from plywood and wiring. Humidity demo: use a damp sponge in a separate spill tray away from electronics. Do not light a fire, burn material inside, release flammable gas, or install a heater in the model. Any smoke-sensor challenge must use a method approved for the actual sensor and demonstration venue; synthetic input testing can demonstrate the alert path but must be labelled as simulated.

The room is an indoor educational model. It is not a fire-resistant telecom shelter or a certified detector enclosure.

## Assembly sequence

1. Measure plywood thickness and actual rack, boards, fan and connectors. Mark all panels and check the cut list before sawing.
2. Cut the solid wall panels and air inlet opening. Drill fan mounting and cable holes from the actual parts. Sand edges.
3. Dry-fit base, walls and roof. Check 500 × 400 footprint, square corners and an easy roof fit.
4. Fit cleats; glue and screw walls to the base and each other. Keep roof removable. Seal/paint and let the finish fully cure before installing sensors.
5. Fit mesh, fan guards, roof catches and roof locating blocks. Install rack and electronics on standoffs.
6. Route and label cables, add strain relief and verify supply polarity before powering. Confirm the fan direction and that no wire can touch its blades.
7. With the roof closed, verify readings, fan activation, buzzer and the low-voltage power-loss event. Record actual temperature response and any airflow effect on sensing. Verify the monitoring node remains running when the monitored rail is switched off.

## Deliverables and verification

- miniature-telecom-room-layout.svg: schematic floor plan and front elevation; dimension labels govern, not screen scale.
- miniature-telecom-room-concept-v2.png: concept illustration without doors or glazing. The renderer still shows the front wall cut away for interior visibility; build it FULL HEIGHT as shown in the dimensioned elevation. Access is through the roof only. This document governs construction. The earlier concept image is superseded.
- Checked mathematically: shell dimensions, butt-joint panel sizes, solid wall continuity, panel area and layout envelopes.
- Not yet checked physically: component mounting holes, actual plywood thickness, fan clearance/flow, sensor behavior, wiring, structural strength or hardware operation.
