FROM python:3.12-slim-bookworm AS runtime
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PIP_NO_CACHE_DIR=1
WORKDIR /app
RUN apt-get update && apt-get install -y --no-install-recommends libgomp1 libstdc++6 curl \
    && rm -rf /var/lib/apt/lists/* \
    && groupadd --system skillgap && useradd --system --gid skillgap --home-dir /app skillgap
COPY requirements.txt ./requirements.txt
RUN pip install --no-cache-dir -r requirements.txt
COPY --chown=skillgap:skillgap backend ./backend
COPY --chown=skillgap:skillgap src ./src
COPY --chown=skillgap:skillgap data/config ./data/config
COPY --chown=skillgap:skillgap data/raw ./data/raw
COPY --chown=skillgap:skillgap models ./models
COPY --chown=skillgap:skillgap alembic.ini ./alembic.ini
USER skillgap
EXPOSE 8000
HEALTHCHECK --interval=15s --timeout=5s --start-period=30s --retries=5 CMD curl --fail http://127.0.0.1:8000/health || exit 1
CMD ["uvicorn", "backend.app.main:app", "--host", "0.0.0.0", "--port", "8000", "--workers", "1", "--timeout-graceful-shutdown", "30"]
