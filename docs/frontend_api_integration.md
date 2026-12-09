# Frontend API integration

`src/api/client.ts` is the only browser HTTP boundary. It accepts a configurable `VITE_API_BASE_URL`, applies a 15-second timeout, sends JSON bodies, uses `credentials: omit`, reads profile credentials from in-memory Zustand state, and maps the backend's structured `{ error: { code, message, request_id } }` response to `ApiError`. Mutations are not retried. Read requests use TanStack Query with bounded stale time and a single retry.

Profile operations use the actual `X-Profile-Token` header expected by the backend. The UUID is a record identifier, not an authorization credential. Profile token values are excluded from Zustand persistence, URLs, errors, and app logging. `POST /api/v1/profiles` returns the token once. The onboarding route verifies a manually saved ID and access key with `GET /api/v1/profiles/{profile_id}` and keeps the key in memory only. The backend has no token reset endpoint, so a lost key cannot be recovered. End session and deletion clear query cache; deletion requires confirmation.

The Vite development proxy avoids broad development CORS changes. For another origin, configure `VITE_API_BASE_URL` to a trusted backend and configure the backend's allowed CORS origin narrowly. Do not put secrets in any `VITE_*` variable.

The frontend consumes the backend catalog and actual analysis results. It does not provide mock fallbacks in the running app. Model explanation requests are user-triggered to avoid expensive computation during page rendering. Career choices and skill scores are user-controlled; zero and unassessed values remain distinct.
