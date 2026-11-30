# Frontend guidance

- Read `../AGENTS.md` for shared project context.
- Read `DESIGN.md` before UI changes and use its palette, typography, spacing, and component conventions.
- `index.html` is the existing dashboard prototype. It currently loads Tailwind, fonts, and icons from external services.
- Build on the existing page and keep the design consistent unless the user requests a redesign.
- Keep layouts responsive and controls keyboard-accessible, with meaningful labels and visible focus states.
- Distinguish sample readings from live telemetry. When integrating data, handle loading, empty, error, and stale/offline states.
- For visual or interaction changes, check the affected page at desktop and mobile sizes and exercise changed controls when browser tooling is available.
- No package-based build or test workflow is established yet; record real commands when one is added.
