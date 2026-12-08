# Phase 9 backend API

The FastAPI service exposes 44 API operations across health, catalogs, profile
assessments, predictions, skill gap analysis, recommendations, roadmaps,
progress, and explainability. OpenAPI is available at `/openapi.json`, with
Swagger UI at `/docs` and ReDoc at `/redoc`.

## Start the service

The backend requires PostgreSQL. Copy `.env.example` to `.env`, set a database
URL for a PostgreSQL database, then apply the schema and start Uvicorn:

```powershell
Copy-Item .env.example .env
.\venv\Scripts\python.exe -m alembic upgrade head
.\venv\Scripts\python.exe -m uvicorn backend.app.main:app --reload
```

`/health` reports that the process is serving. `/ready` checks PostgreSQL,
static datasets, the prerequisite graph, and the trained model. A missing model
is an explicit degraded state: catalog, gap, recommendation, and roadmap
operations can still use the existing Phase 1–8 engines, while prediction and
model-explanation operations return a service-unavailable response.

## Profile access and privacy

`POST /api/v1/profiles` returns a one-time random access token. Send it in the
`X-Profile-Token` header for every profile-scoped operation. The database stores
only the SHA-256 hash of the 256-bit token; application request logs never
include request bodies or authorization headers. A token for another profile
does not grant access. Profile deletion removes the profile and associated
assessments, goals, predictions, gap analyses, roadmaps, tasks, and progress
events through ORM cascades and PostgreSQL foreign keys.

Request schemas reject unknown fields and non-finite values. The body-size,
batch, and explainability limits are configurable through `SKILLGAP_*`
settings. CORS uses exact origins; wildcards and origins containing paths are
rejected. API validation errors return a stable error envelope without echoing
submitted values.

## Persistence

Alembic owns ten PostgreSQL tables: `student_profiles`, `skill_assessments`,
`career_goals`, `career_predictions`, `skill_gap_analyses`,
`learning_roadmaps`, `roadmap_tasks`, `task_dependencies`, `progress_events`,
and `roadmap_revisions`. Assessment history is append-only; the latest
assessment per skill forms the current profile. Roadmaps and predictions store
the engine result snapshot and model version used to create it.

The repository layer is in `backend/app/repositories.py`. API orchestration
delegates career comparison, skill gap, resource/project ranking, roadmap
planning, and model inference to the existing `src/skillgap` engines rather
than reimplementing that logic.

## Validation

The unit suite uses an isolated in-memory SQLite database for fast request and
model checks. PostgreSQL integration checks run only when
`SKILLGAP_TEST_DATABASE_URL` is configured; they connect to PostgreSQL and
verify the Alembic schema, token hashing, and profile data deletion. They do
not substitute SQLite for integration validation.

With the configured PostgreSQL database migrated and the Phase 2–8 artifacts
generated, run:

```powershell
.\venv\Scripts\python.exe -m pytest -q
.\venv\Scripts\python.exe -m backend.demo --output-dir reports/backend
```

The demonstration checks API readiness, OpenAPI, profile scoping, assessment,
prediction, skill-gap and recommendation calls, roadmap revision and progress,
explainability, and deletion cascades. It writes JSON and Markdown validation
reports without recording access tokens. GitHub Actions provisions a temporary
PostgreSQL 16 service, applies migrations, runs the complete suite and
demonstration, publishes the observed counts/statuses in the job summary, and
uploads `skillgap-phase-9-reports`.

Career classification uses synthetic generated training data; neither model
scores nor deterministic comparisons establish real-world employability,
ability, or career suitability. SHAP status in the report reflects the actual
runtime attempt; deterministic explanations remain the fallback when SHAP is
unavailable.
