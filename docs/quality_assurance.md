# Phase 11 quality assurance

Phase 11 expands regression coverage for API authorization, request privacy, unavailable static data, PostgreSQL integrity and rollback, deterministic intelligence invariants, React flows, and real-browser accessibility/responsive behavior. Ruff, Bandit, npm audit, TypeScript, ESLint, Vitest coverage, the production build, PostgreSQL integration, and Playwright run as explicit CI steps. Failing test and audit exit codes remain authoritative.

Run-generated evidence is stored in `reports/quality/` in the `skillgap-phase-11-quality-reports` GitHub Actions artifact. Report files are generated from tool output; local missing runtimes or skipped checks are recorded as unavailable. Coverage thresholds are deferred until actual measurements are reviewed. Model weights and training selection are unchanged; the project’s synthetic-data and responsible-use limits remain in the model card and README.
