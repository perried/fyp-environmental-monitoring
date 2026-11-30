# Backend guidance

- Read `../AGENTS.md` for shared project context.
- This folder is reserved for backend implementation; no framework, database, or transport has been selected yet.
- Keep telemetry ingestion, validation, persistence, and dashboard API responsibilities clear.
- Validate incoming device data and document units, timestamps, device identifiers, and error responses in the implemented contract.
- Keep configuration and credentials outside source code and provide examples with placeholders.
- When implementing behavior, test relevant valid and invalid payloads and failure cases using the selected stack's tools.
- Document setup, configuration, database migrations if applicable, and actual run/test commands as implementation is introduced.
