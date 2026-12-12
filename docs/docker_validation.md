# Docker integration validation

GitHub Actions job `Phase 12.1 isolated Docker integration` validates Compose, builds images, starts the isolated `skillgap121` project, checks PostgreSQL and Alembic, probes backend readiness and frontend/API routing, and verifies the backend runs as a non-root user without publishing backend or database ports.

The smoke script creates a synthetic profile, stores an assessment, restarts only the Compose backend, confirms the profile data remains accessible, invokes prediction, skill-gap analysis and roadmap creation, then deletes the profile. It emits `reports/deployment/container_smoke.json` with the profile token redacted. Other reports capture service status, image sizes, security checks, and sanitized container logs. The workflow always uploads the evidence and removes only its own ephemeral CI project and volume.

Local equivalent commands are in `docker_setup.md`. The local validation environment must have a working Docker daemon; no daemon access is assumed by static checks.
