# FYP project guidance

## Project structure

This final year project is an environmental monitoring system with three code areas:

- `frontend/`: dashboard UI; `DESIGN.md` defines the design system and `index.html` is the initial page.
- `backend/`: server-side services, telemetry ingestion, storage, and dashboard APIs.
- `node/`: ESP32 firmware for the monitoring node. Here, node means the embedded device, not Node.js.
- `project docs/`: reference documents for project requirements.

## Working conventions

- Read the relevant subfolder's `AGENTS.md` before editing its files. When starting inside a subfolder, also read this root file.
- Follow the user's current instructions and keep changes focused on the requested work.
- Consult relevant project documents before implementing domain requirements; distinguish confirmed requirements from assumptions.
- Keep UI, server logic, and firmware in their respective folders.
- Frameworks, database, communication protocol, and ESP32 toolchain are not yet established. Do not describe proposed choices as existing decisions.
- When defining or changing telemetry or API contracts, document field names, units, timestamps, identifiers, and error behavior, and keep affected producers and consumers consistent.
- Keep credentials out of source code; provide placeholder configuration examples when needed.
- Document actual setup, build, and test commands as each component is introduced.
- Run checks appropriate to the change and report what was verified and what could not be tested. Do not claim hardware verification from compilation alone.
