from fastapi import APIRouter, Request
from fastapi.responses import JSONResponse
from sqlalchemy import text

from backend.app.database import SessionLocal

router = APIRouter(tags=["Health"])


@router.get("/health")
def health():
    return {"status": "ok"}


@router.get("/ready")
def readiness(request: Request):
    checks = {"database": False, "model": request.app.state.model is not None,
              "datasets": request.app.state.data is not None,
              "prerequisites": request.app.state.data is not None,
              "explanations": request.app.state.model is not None and request.app.state.data is not None}
    try:
        with SessionLocal() as session:
            checks["database"] = session.execute(
                text("SELECT to_regclass('public.student_profiles')")
            ).scalar_one() is not None
    except Exception:
        pass
    ready = all(checks.values())
    return JSONResponse({"status": "ready" if ready else "degraded", "components": checks,
        "version": request.app.state.settings.app_version}, status_code=200 if ready else 503)


@router.get("/api/v1/info")
def info(request: Request):
    return {"name": request.app.state.settings.app_name, "version": request.app.state.settings.app_version,
            "environment": request.app.state.settings.environment,
            "components": {"model": request.app.state.model is not None, "datasets": request.app.state.data is not None}}
