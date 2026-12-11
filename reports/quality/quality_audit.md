# Initial quality audit

## Evidence reviewed

The Phase 11 review inspected the current FastAPI routers/schemas, SQLAlchemy entities and Alembic revision, profile token handling, request middleware and exception handlers, React session/client and resource-link handling, current pytest/Vitest/Playwright files, the CI workflow, and model/intelligence service call paths.

## Confirmed findings corrected in this change set

1. The HTTP middleware logged request paths that contain profile IDs and accepted arbitrary client request IDs into response/log context. Logs now omit paths and request IDs are parsed as UUIDs or generated server-side.
2. The generic exception handler emitted tracebacks. It now records only request ID and exception class; its regression test inspects both response and log output.
3. Several catalog-dependent endpoints could dereference missing static data while readiness correctly reported degraded. They now return the documented structured 503 `catalog_unavailable` response, with regression cases covering affected route groups.
4. The assessment page's effect referenced `form.reset` through an unstable object dependency and produced the known hook warning. It now depends on the extracted stable reset callback.
5. Mobile workspace navigation had no Escape close/focus return behavior. A source-level handler and browser assertion were added.
6. Profile creation errors were not announced with an alert role. The error notice now carries `role=alert`.
7. Batch prediction checked model availability before verifying ownership of every requested profile, so an unauthorized caller could distinguish model availability. It now authorizes all targets before checking or invoking the model.

## Gaps to be measured

The starting checked-in tests exercise only a subset of the API and UI surface. PostgreSQL constraints/history/concurrency and bounded engine properties gain coverage; frontend component and browser coverage expands. Actual coverage percentages, unresolved lint/security findings, dependency advisories, axe violations, responsive results, bundle metrics and latency values are pending the Phase 11 workflow run. Manual assistive-technology review and deployment-specific infrastructure logging are outside automated CI evidence.
