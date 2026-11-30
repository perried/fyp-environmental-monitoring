# ESP32 node guidance

- Read `../AGENTS.md` for shared project context.
- This folder contains ESP32 firmware, not a Node.js service.
- Board model, sensors, wiring, firmware framework, and communication protocol are not yet established. Confirm requirements from project documentation or the user before depending on specific hardware details.
- Document pin assignments, sensor units, sampling intervals, and required libraries alongside the implementation.
- Keep Wi-Fi credentials and service secrets outside committed source files; provide placeholder configuration examples.
- Keep transmitted telemetry consistent with the documented backend contract.
- Account for sensor read failures and network disconnections; prefer bounded retries and avoid blocking sampling indefinitely.
- Document the selected toolchain and actual build, flash, and serial-monitor commands. Report compilation and physical-device testing separately.
