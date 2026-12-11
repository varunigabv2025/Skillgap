from contextlib import asynccontextmanager
import logging

import pandas as pd
from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.encoders import jsonable_encoder
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException

from .api.v1.router import api_router
from .config import get_settings
from .exceptions import APIProblem
from .logging_config import configure_logging
from .middleware import RequestContextMiddleware
from .services.intelligence import load_runtime_model, load_static

logger = logging.getLogger(__name__)
_SHAP_RUNTIME_CACHE: dict[tuple[str, int | None], dict] = {}


def _shap_cache_key(settings) -> tuple[str, int | None]:
    artifact = settings.model_artifact_path / "career_classifier.joblib"
    try:
        modified_ns = artifact.stat().st_mtime_ns
    except OSError:
        modified_ns = None
    return str(settings.model_artifact_path.resolve()), modified_ns


@asynccontextmanager
async def lifespan(app: FastAPI):
    settings = app.state.settings
    configure_logging(settings.logging_level)
    app.state.data = None
    app.state.model, app.state.model_metadata = load_runtime_model(settings)
    shap_key = _shap_cache_key(settings)
    cached_shap_status = _SHAP_RUNTIME_CACHE.get(shap_key)
    app.state.shap_status = dict(cached_shap_status) if cached_shap_status else {
        "available": False, "method": "deterministic_fallback"}
    try:
        app.state.data = load_static(settings)
        app.state.explanation_background = pd.read_csv(settings.dataset_directory / "students.csv").drop(
            columns=["student_id", "career", "is_synthetic"], errors="ignore")
        if cached_shap_status is None and app.state.model is not None and not app.state.explanation_background.empty:
            from src.skillgap.shap_explainer import explain_with_shap
            background = app.state.explanation_background
            profile = background.iloc[:1]
            shap_status = explain_with_shap(app.state.model, background, profile,
                [str(label) for label in app.state.model.classes_], max_background=10)
            shap_status.pop("local_values", None)
            _SHAP_RUNTIME_CACHE[shap_key] = shap_status
            app.state.shap_status = dict(shap_status)
        elif cached_shap_status is None:
            try:
                import shap
                app.state.shap_status = {"available": True, "version": shap.__version__,
                                         "method": "shap_imported_execution_deferred"}
            except (ImportError, OSError) as exc:
                app.state.shap_status = {"available": False, "method": "deterministic_fallback",
                                         "reason": type(exc).__name__}
            _SHAP_RUNTIME_CACHE[shap_key] = dict(app.state.shap_status)
    except (OSError, ValueError, KeyError) as exc:
        logger.warning("static intelligence data unavailable (%s)", type(exc).__name__)
        app.state.explanation_background = pd.DataFrame()
    yield


def create_app(*, settings=None) -> FastAPI:
    resolved = settings or get_settings()
    app = FastAPI(title=resolved.app_name, version=resolved.app_version, debug=resolved.debug,
                  lifespan=lifespan, docs_url="/docs", redoc_url="/redoc", openapi_url="/openapi.json")
    app.state.settings = resolved
    app.add_middleware(RequestContextMiddleware, max_request_bytes=resolved.max_request_bytes)
    app.add_middleware(CORSMiddleware, allow_origins=resolved.allowed_cors_origins,
                       allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE"],
                       allow_headers=["Authorization", "Content-Type", "X-Profile-Token", "X-Request-ID"],
                       allow_credentials=False)
    app.include_router(api_router)

    @app.exception_handler(APIProblem)
    async def handle_problem(request: Request, exc: APIProblem):
        return JSONResponse(status_code=exc.status_code, content={"error": {
            "code": exc.code, "message": exc.message, "request_id": request.state.request_id}})

    @app.exception_handler(RequestValidationError)
    async def handle_validation_error(request: Request, exc: RequestValidationError):
        details = [{"location": [str(part) for part in error.get("loc", ())],
                    "code": error.get("type", "invalid")}
                   for error in exc.errors()]
        return JSONResponse(status_code=422, content={"error": {"code": "validation_error",
            "message": "Request validation failed.", "details": details,
            "request_id": request.state.request_id}})

    @app.exception_handler(StarletteHTTPException)
    async def handle_http_error(request: Request, exc: StarletteHTTPException):
        codes = {404: "not_found", 405: "method_not_allowed"}
        return JSONResponse(status_code=exc.status_code, content={"error": {
            "code": codes.get(exc.status_code, "http_error"),
            "message": "The requested operation could not be completed.",
            "request_id": request.state.request_id}})

    @app.exception_handler(Exception)
    async def handle_unexpected(request: Request, exc: Exception):
        logger.error("unhandled request error request_id=%s category=%s",
                     request.state.request_id, type(exc).__name__)
        return JSONResponse(status_code=500, content={"error": {"code": "internal_error",
            "message": "An unexpected server error occurred.", "request_id": request.state.request_id}})
    return app


app = create_app()
