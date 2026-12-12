# Local Docker deployment

Phase 12.1 runs the React frontend behind Nginx, FastAPI, a one-shot Alembic migration service, and PostgreSQL. PostgreSQL and FastAPI are reachable only on the Compose internal network. The frontend is published to `127.0.0.1:8080` and joins the internal network to proxy API requests.

## Start

Install Docker Desktop with its Linux engine enabled, then from the repository root:

```powershell
Copy-Item .env.example .env
# Set POSTGRES_PASSWORD in .env to a unique local value.
docker compose -p skillgap121 config --quiet
docker compose -p skillgap121 build
docker compose -p skillgap121 up -d
docker compose -p skillgap121 ps -a
```

Open `http://127.0.0.1:8080/app/overview`. Health endpoints are `/health` and `/ready`. Compose runs `alembic upgrade head` once after PostgreSQL becomes healthy and before backend startup. The named `skillgap121_postgres_data` volume persists database state.

## Validate and stop

```powershell
docker compose -p skillgap121 exec postgres pg_isready -U skillgap -d skillgap
docker compose -p skillgap121 exec postgres psql -U skillgap -d skillgap -c 'select version_num from alembic_version'
Invoke-RestMethod http://127.0.0.1:8080/health
Invoke-RestMethod http://127.0.0.1:8080/ready
docker compose -p skillgap121 logs --no-color --tail 100 postgres migrate backend frontend
docker compose -p skillgap121 down
```

`down` preserves the named database volume. Do not use `down --volumes` for a deployment containing data. Backend and PostgreSQL have no host-published ports. The backend runs as the image's unprivileged `skillgap` user, with a read-only root filesystem, dropped capabilities, and no-new-privileges.

## Configuration and troubleshooting

The root `.env.example` lists supported `POSTGRES_*`, `FRONTEND_PORT`, version, limits and logging settings. Keep `.env` private; Compose interpolates `POSTGRES_PASSWORD` into the service environment and it must never be committed. The frontend uses same-origin relative API routes, so no secret or API credential is baked into its build.

If startup fails, inspect `docker compose -p skillgap121 ps -a` and service logs. A failed `migrate` service blocks backend startup; inspect its Alembic error and correct the migration or database configuration before retrying. A degraded `/ready` reports component flags; check for missing trusted model files, generated datasets, prerequisite configuration, or unapplied migrations. If port 8080 is occupied, stop only the service you own or adjust `FRONTEND_PORT` in local configuration. Never remove a database volume as a troubleshooting shortcut.

The model and generated datasets are included in the backend build context from this repository. The existing model loader validates metadata and feature ordering before loading the repository-generated artifact; do not use untrusted joblib files.
