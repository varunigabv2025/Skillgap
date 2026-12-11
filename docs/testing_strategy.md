# Testing strategy

SkillGap validation is split by cost and dependency boundary. `tests/` verifies the data and learning-intelligence engine; `backend/tests/` verifies API behaviour and PostgreSQL persistence; `frontend/src/**/*.test.tsx` exercises React components with isolated mocks; and `frontend/e2e/` exercises the built application with the real FastAPI and disposable PostgreSQL services in GitHub Actions.

## Commands

```text
python -m pytest -q
python -m pytest -q --cov=backend --cov=src/skillgap --cov-report=term-missing
ruff check backend src tests
bandit -r backend src -ll
cd frontend && npm ci
cd frontend && npm run typecheck && npm run lint
cd frontend && npm run test:coverage
cd frontend && npm run build
cd frontend && npx playwright install --with-deps chromium && npm run test:e2e
```

The PostgreSQL suite runs only when `SKILLGAP_TEST_DATABASE_URL` points at a disposable PostgreSQL instance. CI applies Alembic migrations before the suite. Never point this variable at a production database.

## Coverage and evidence

Backend coverage is reported separately for `backend` and `src/skillgap` from pytest-cov JSON. Frontend coverage is emitted by Vitest's V8 provider. Baselines are recorded as measured; this phase does not set percentage gates before those measurements are reviewed. CI uploads JUnit, coverage, dependency, accessibility, responsive, performance and ML regression evidence under `skillgap-phase-11-quality-reports`. A missing report must be treated as unavailable, not as a pass.

Property tests use bounded examples and retain direct example-based tests. Browser tests use synthetic profiles and delete them after use. Accessibility results from axe are automated; manual screen-reader, keyboard-device and visual review is separately identified and is not claimed by CI.
