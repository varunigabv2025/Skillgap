# Frontend setup

Requirements: Node.js 22 LTS and npm (`frontend/.nvmrc` selects Node 22). From the repository root:

```powershell
cd frontend
npm ci
npm run dev
```

Vite proxies `/api`, `/health`, and `/ready` to `http://127.0.0.1:8000`. Set `VITE_API_BASE_URL` only when the backend is hosted at a different trusted origin. That value is public configuration and must never contain credentials.

Start the API in a second terminal after preparing datasets/model assets as described in [backend_api.md](backend_api.md):

```powershell
python -m alembic upgrade head
python -m uvicorn backend.app.main:app --host 127.0.0.1 --port 8000
```

Useful commands from `frontend/`:

```powershell
npm run typecheck
npm run lint
npm test
npm run build
npm run preview
npm run test:e2e
```

Playwright expects the production preview on port 4173. The CI browser integration starts a real API against its PostgreSQL service; local PostgreSQL is optional for isolated frontend unit tests and public landing-page browser checks. Do not commit `.env.local`, profile access tokens, screenshots containing credentials, or local build output.

Production build files are written to `frontend/dist/`; this directory is ignored by Git. No public deployment is configured.
