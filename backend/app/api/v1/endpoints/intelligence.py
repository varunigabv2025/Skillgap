from datetime import datetime, timezone

from fastapi import APIRouter, Depends, Header, Request
from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.app.database import get_db
from backend.app.exceptions import APIProblem
from backend.app.models import CareerPrediction, SkillAssessment, SkillGapAnalysis
from backend.app.schemas.api import BatchPredictionRequest, CareerRequest, PredictionRequest, RecommendationRequest
from backend.app.security import require_profile, token_hash
from backend.app.services.intelligence import (predict_with_model, serialize_comparison, serialize_gap,
    require_static_data, serialize_recommendations, skill_profile_from_rows)
from src.skillgap.data_validation import SKILLS

router = APIRouter(prefix="/api/v1", tags=["Intelligence"])


def _profile(request: Request, db: Session, profile_id: str):
    rows = db.scalars(select(SkillAssessment).where(SkillAssessment.profile_id == profile_id)).all()
    return skill_profile_from_rows(rows)


def _authorized(profile_id: str, x_profile_token: str | None, db: Session):
    if not x_profile_token or not x_profile_token.strip():
        raise APIProblem(401, "profile_access_required", "A profile access token is required.")
    from backend.app.models import StudentProfile
    profile = db.get(StudentProfile, profile_id)
    import secrets
    if profile is None or not secrets.compare_digest(profile.token_hash, token_hash(x_profile_token)):
        raise APIProblem(404, "profile_not_found", "Profile was not found or access was denied.")
    return profile


def _require_model(request):
    if request.app.state.model is None:
        raise APIProblem(503, "model_unavailable", "A compatible trained model is not available.")
    return request.app.state.model, request.app.state.model_metadata


@router.post("/predictions")
def predict(body: PredictionRequest, request: Request, x_profile_token: str | None = Header(default=None), db: Session = Depends(get_db)):
    _authorized(body.profile_id, x_profile_token, db)
    model, metadata = _require_model(request)
    profile = body.skills if body.skills is not None else _profile(request, db, body.profile_id)
    try:
        result = predict_with_model(model, metadata, profile)
    except ValueError as exc:
        raise APIProblem(422, "invalid_skill_profile", str(exc)) from exc
    record = CareerPrediction(profile_id=body.profile_id, model_version=metadata.get("model_version", "unknown"),
        assessment_snapshot={k: v for k, v in profile.items() if v is not None},
        predicted_profile=result["predicted_career_profile"], class_scores=result["ranked_class_scores"])
    db.add(record); db.commit()
    return {**result, "prediction_id": record.prediction_id, "model_version": record.model_version,
            "assessment_completeness": sum(v is not None for v in profile.values()) / len(SKILLS)}


@router.post("/predictions/batch")
def predict_batch(body: BatchPredictionRequest, request: Request, x_profile_token: str | None = Header(default=None), db: Session = Depends(get_db)):
    if len(body.profiles) > request.app.state.settings.max_batch_size:
        raise APIProblem(422, "batch_limit_exceeded", "Batch size exceeds the configured limit.")
    # Authorize every target before checking model availability or computing any result.
    # This avoids exposing model state to callers who do not own all requested profiles.
    for item in body.profiles:
        _authorized(item.profile_id, x_profile_token, db)
    items = []
    records = []
    model, metadata = _require_model(request)
    for item in body.profiles:
        profile = item.skills if item.skills is not None else _profile(request, db, item.profile_id)
        try:
            result = predict_with_model(model, metadata, profile)
        except ValueError as exc:
            raise APIProblem(422, "invalid_skill_profile", str(exc)) from exc
        record = CareerPrediction(profile_id=item.profile_id, model_version=metadata.get("model_version", "unknown"),
            assessment_snapshot={key: value for key, value in profile.items() if value is not None},
            predicted_profile=result["predicted_career_profile"], class_scores=result["ranked_class_scores"])
        db.add(record)
        records.append((record, result, profile))
    db.flush()
    for record, result, profile in records:
        items.append({**result, "prediction_id": record.prediction_id, "model_version": record.model_version,
                      "assessment_completeness": sum(value is not None for value in profile.values()) / len(SKILLS)})
    db.commit()
    return {"items": items}


@router.get("/profiles/{profile_id}/predictions")
def prediction_history(profile_id: str, profile=Depends(require_profile), db: Session = Depends(get_db)):
    rows = db.scalars(select(CareerPrediction).where(CareerPrediction.profile_id == profile_id)
                      .order_by(CareerPrediction.created_at.desc()).limit(100)).all()
    return {"items": [{"prediction_id": r.prediction_id, "model_version": r.model_version,
                        "predicted_career_profile": r.predicted_profile, "class_scores": r.class_scores,
                        "created_at": r.created_at} for r in rows]}


@router.post("/skill-gap/analyze")
def skill_gap(body: CareerRequest, request: Request, x_profile_token: str | None = Header(default=None), db: Session = Depends(get_db)):
    _authorized(body.profile_id, x_profile_token, db)
    profile_data = _profile(request, db, body.profile_id)
    try:
        result = serialize_gap(profile_data, body.career, require_static_data(request))
    except (ValueError, FileNotFoundError) as exc:
        raise APIProblem(422, "skill_gap_failed", str(exc)) from exc
    db.add(SkillGapAnalysis(profile_id=body.profile_id, target_career=body.career,
        skill_coverage=result.get("overall_skill_coverage", {}).get("value_pct"),
        assessment_completeness=result["assessment_completeness"]["completeness_pct"], result=result))
    db.commit()
    return result


@router.post("/skill-gap/compare")
def compare(body: PredictionRequest, request: Request, x_profile_token: str | None = Header(default=None), db: Session = Depends(get_db)):
    _authorized(body.profile_id, x_profile_token, db)
    profile_data = body.skills or _profile(request, db, body.profile_id)
    return serialize_comparison(profile_data, require_static_data(request))


@router.get("/profiles/{profile_id}/skill-gap-history")
def gap_history(profile_id: str, profile=Depends(require_profile), db: Session = Depends(get_db)):
    rows = db.scalars(select(SkillGapAnalysis).where(SkillGapAnalysis.profile_id == profile_id)
                      .order_by(SkillGapAnalysis.created_at.desc()).limit(100)).all()
    return {"items": [{"analysis_id": r.analysis_id, "target_career": r.target_career,
                        "assessment_completeness": r.assessment_completeness, "created_at": r.created_at,
                        "result": r.result} for r in rows]}


@router.post("/recommendations/resources")
def resources(body: RecommendationRequest, request: Request, x_profile_token: str | None = Header(default=None), db: Session = Depends(get_db)):
    _authorized(body.profile_id, x_profile_token, db)
    result = serialize_recommendations(_profile(request, db, body.profile_id), body.career, require_static_data(request),
        top_k=body.top_k, resource_type=body.resource_type, difficulty=body.difficulty,
        available_hours=body.available_hours, preferred_skills=body.preferred_skills)
    return {"items": result["resources"], "readiness_groups": result["resource_groups"], "limitations": result["limitations"]}


@router.post("/recommendations/projects")
def projects(body: RecommendationRequest, request: Request, x_profile_token: str | None = Header(default=None), db: Session = Depends(get_db)):
    _authorized(body.profile_id, x_profile_token, db)
    result = serialize_recommendations(_profile(request, db, body.profile_id), body.career, require_static_data(request),
        top_k=body.top_k, resource_type=body.resource_type, difficulty=body.difficulty,
        available_hours=body.available_hours, preferred_skills=body.preferred_skills)
    return {"items": result["projects"], "readiness_groups": result["project_groups"], "limitations": result["limitations"]}


@router.post("/recommendations/combined")
def combined(body: RecommendationRequest, request: Request, x_profile_token: str | None = Header(default=None), db: Session = Depends(get_db)):
    _authorized(body.profile_id, x_profile_token, db)
    return serialize_recommendations(_profile(request, db, body.profile_id), body.career, require_static_data(request),
        top_k=body.top_k, resource_type=body.resource_type, difficulty=body.difficulty,
        available_hours=body.available_hours, preferred_skills=body.preferred_skills)
