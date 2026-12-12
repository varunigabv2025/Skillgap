# Phase 12.1 deployment architecture

The Compose project has four services: PostgreSQL, a one-shot Alembic migration runner, FastAPI, and Nginx serving the Vite build. PostgreSQL, migrations, and FastAPI use the internal-only network. Nginx joins that network and the bridge network and is the only service with a host port, bound to loopback at `127.0.0.1:8080`.

Nginx serves SPA fallback routes, sends `/health` and `/ready` to FastAPI, and proxies `/api/` to FastAPI. PostgreSQL data lives in a named volume. Compose dependencies gate migration on PostgreSQL health, backend on successful migration, and frontend on backend health. Runtime images use a non-root process where supported; the backend filesystem is read-only apart from temporary storage.

The backend image contains pinned Python dependencies, application source, prerequisite configuration, generated datasets, and the trusted trained model artifact. The frontend image builds using Node 22.23.5 and npm 11.21.3 with `npm ci`, then serves only compiled static assets from Nginx.
