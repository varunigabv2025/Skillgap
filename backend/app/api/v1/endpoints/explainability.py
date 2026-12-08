from fastapi import APIRouter, Depends, Header, Request
from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.app.database import get_db
from backend.app.exceptions import APIProblem
from backend.app.models import SkillAssessment
from backend.app.security import require_profile
from backend.app.schemas.api import ExplainRequest
from backend.app.services.intelligence import skill_profile_from_rows
from backend.app.api.v1.endpoints.intelligence import _authorized
from src.skillgap.feature_importance import extract_global_importance
from src.skillgap.local_explanations import explain_profile
from src.skillgap.sensitivity_analysis import analyze_sensitivity

router = APIRouter(prefix="/api/v1/explainability", tags=["Explainability"])


def _model(request):
    if request.app.state.model is None:
        raise APIProblem(503, "model_unavailable", "A compatible trained model is not available.")
    return request.app.state.model


@router.get("/model")
def model_info(request: Request):
    if request.app.state.model_metadata is None:
        return {"available": False, "method": "unavailable", "limitations": "No compatible trusted model artifact is loaded."}
    model = request.app.state.model
    return {"available": True, "model": {"model_name": request.app.state.model_metadata["model_name"],
            "classifier": type(model.named_steps["classifier"]).__name__,
            "feature_order": list(model.feature_names_in_), "classes": [str(v) for v in model.classes_]},
            "explanation_capability": request.app.state.shap_status}


@router.get("/global")
def global_importance(request: Request):
    model = _model(request)
    return extract_global_importance(model)


@router.post("/prediction")
def local_explanation(body: ExplainRequest, request: Request, x_profile_token: str | None = Header(default=None), db: Session = Depends(get_db)):
    profile_id = body.profile_id
    _authorized(profile_id, x_profile_token, db)
    model = _model(request)
    rows = db.scalars(select(SkillAssessment).where(SkillAssessment.profile_id == profile_id)).all()
    profile = body.skills or skill_profile_from_rows(rows)
    try:
        return explain_profile(model, profile, request.app.state.explanation_background,
                               request.app.state.model_metadata["career_labels"])
    except (ValueError, TypeError) as exc:
        raise APIProblem(422, "explanation_failed", str(exc)) from exc


@router.post("/sensitivity")
def sensitivity(body: ExplainRequest, request: Request, x_profile_token: str | None = Header(default=None), db: Session = Depends(get_db)):
    profile_id = body.profile_id
    _authorized(profile_id, x_profile_token, db)
    model = _model(request)
    rows = db.scalars(select(SkillAssessment).where(SkillAssessment.profile_id == profile_id)).all()
    profile = body.skills or skill_profile_from_rows(rows)
    try:
        result = analyze_sensitivity(model, profile)
    except (ValueError, TypeError) as exc:
        raise APIProblem(422, "sensitivity_failed", str(exc)) from exc
    if len(result["feature_changes"]) > request.app.state.settings.max_explainability_profiles * 10:
        raise APIProblem(429, "complexity_limit_exceeded", "Sensitivity result exceeds configured limits.")
    return result


@router.post("/counterfactual")
def counterfactual(body: ExplainRequest, request: Request, x_profile_token: str | None = Header(default=None), db: Session = Depends(get_db)):
    from src.skillgap.counterfactual import search_counterfactual
    from src.skillgap.data_validation import CAREERS
    profile_id = body.profile_id
    _authorized(profile_id, x_profile_token, db)
    model = _model(request)
    rows = db.scalars(select(SkillAssessment).where(SkillAssessment.profile_id == profile_id)).all()
    profile = body.skills or skill_profile_from_rows(rows)
    target = body.target_career
    if target not in CAREERS:
        raise APIProblem(422, "unsupported_career", "target_career must be a supported synthetic profile.")
    try:
        return search_counterfactual(model, profile, target, max_changed_features=2, step=10, max_candidates=250)
    except ValueError as exc:
        raise APIProblem(422, "counterfactual_failed", str(exc)) from exc


@router.get("/reliability")
def reliability(request: Request):
    model = _model(request)
    return {"available": True, "model_version": request.app.state.model_metadata.get("model_version"),
            "held_out_evaluation": request.app.state.model_metadata.get("final_test_results"),
            "interpretation": "Metrics describe performance on synthetic generated data and do not establish real-world suitability."}
