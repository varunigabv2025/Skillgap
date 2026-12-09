# Frontend architecture

The React application lives in `frontend/`. Vite provides development and production builds. Routes are defined in `src/app/App.tsx`; feature UI lives in `src/features`, the HTTP boundary in `src/api/client.ts`, runtime session state in `src/stores/session.ts`, and shared status/data panels in `src/components`.

| Route | Purpose | Backend operations |
| --- | --- | --- |
| `/` | Public product overview | none |
| `/start` | Anonymous profile creation | `POST /api/v1/profiles` |
| `/app/overview` | Profile snapshot and career comparison | assessments, predictions, compare |
| `/app/assessment` | Skill assessment and history | skills, assessments, assessment history |
| `/app/careers` | Supported career catalog | careers, requirements |
| `/app/gap` | Selected career gap analysis | `POST /api/v1/skill-gap/analyze` |
| `/app/recommendations` | Combined resources and projects | `POST /api/v1/recommendations/combined` |
| `/app/roadmap` | Roadmap graph and schedule | roadmap create/read/schedule |
| `/app/progress` | Saved roadmap progress and reassessment | progress/history/reassess/revise |
| `/app/explainability` | Model metadata, reliability and on-demand explanations | explainability model/global/reliability/prediction/sensitivity/counterfactual |
| `/app/settings` | Theme, session clearing and confirmed profile deletion | profile delete |

TanStack Query owns server state and invalidation. Zustand holds the current profile credentials and temporary target career in memory; only the theme preference is persisted. Profile-scoped query keys include the profile ID, and ending a session or deleting its profile clears the query cache.

The browser calls the API client only. Career prediction, gap scoring, recommendation ranking, prerequisite planning, and explainability remain in the backend. Pages show explicit loading, error, and empty states; they do not synthesize runtime API results. Heavy page modules are route-lazy-loaded. The roadmap dependency view uses React Flow and has a separate text task list.

The backend OpenAPI contract is authoritative. The API client currently types commonly consumed responses and validates request inputs at the UI boundary. Before adding an operation, inspect `app.openapi()` and `backend/app/api/v1/endpoints`; do not infer response properties from the UI.

## Known limitations

- The backend issues a one-time profile access token and exposes no token reset endpoint. The access key is shown masked once; a user must save the profile ID and key to restore a session after reload. `/start` verifies both with the API; losing the key means the profile cannot be recovered.
- Requirements and model results are illustrative and use synthetic training data.
- Local browser screenshots and interactive browser verification require a functioning Node/npm install and browser binaries. CI is intended to perform those checks with a temporary PostgreSQL service.
- Assessment-history currently shows event counts; detailed history pagination is not yet exposed as a rich timeline.
- The layout uses semantic native controls and responsive CSS. Automated accessibility scores must be measured by CI before they are reported.
