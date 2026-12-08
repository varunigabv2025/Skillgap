from datetime import datetime, timezone

from fastapi import APIRouter, Depends, Request
from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.app.database import get_db
from backend.app.exceptions import APIProblem
from backend.app.models import CareerGoal, CareerPrediction, LearningRoadmap, SkillAssessment, SkillGapAnalysis, StudentProfile
from backend.app.schemas.api import (AssessmentPut, AssessmentSnapshot, ProfileCreated,
                                    ProfileCreate, ProfileDetails, ProfilePatch)
from backend.app.security import issue_profile_token, require_profile
from backend.app.repositories import ProfileRepository
from backend.app.services.intelligence import skill_profile_from_rows

router = APIRouter(prefix="/api/v1", tags=["Profiles and assessments"])


@router.post("/profiles", status_code=201, response_model=ProfileCreated)
def create_profile(body: ProfileCreate, db: Session = Depends(get_db)):
    token, hashed = issue_profile_token()
    profile = StudentProfile(display_name=body.display_name, token_hash=hashed)
    ProfileRepository.create(db, profile); db.commit(); db.refresh(profile)
    return {"profile_id": profile.profile_id, "display_name": profile.display_name, "access_token": token,
            "created_at": profile.created_at}


@router.get("/profiles/{profile_id}", response_model=ProfileDetails)
def get_profile(profile_id: str, profile=Depends(require_profile)):
    return {"profile_id": profile.profile_id, "display_name": profile.display_name,
            "created_at": profile.created_at, "updated_at": profile.updated_at}


@router.patch("/profiles/{profile_id}", response_model=ProfileDetails)
def patch_profile(profile_id: str, body: ProfilePatch, profile=Depends(require_profile), db: Session = Depends(get_db)):
    if "display_name" in body.model_fields_set:
        profile.display_name = body.display_name
        profile.updated_at = datetime.now(timezone.utc)
    db.commit()
    return {"profile_id": profile.profile_id, "display_name": profile.display_name, "updated_at": profile.updated_at}


@router.delete("/profiles/{profile_id}", status_code=204)
def delete_profile(profile_id: str, profile=Depends(require_profile), db: Session = Depends(get_db)):
    ProfileRepository.delete(db, profile); db.commit()
    return None


@router.put("/profiles/{profile_id}/assessments", response_model=AssessmentSnapshot)
def put_assessments(profile_id: str, body: AssessmentPut, profile=Depends(require_profile), db: Session = Depends(get_db)):
    now = datetime.now(timezone.utc)
    for skill, score in body.skills.items():
        db.add(SkillAssessment(profile_id=profile_id, skill_id=skill, proficiency=score, source=body.source, assessed_at=now))
    db.commit()
    rows = ProfileRepository.assessments(db, profile_id)
    scores = skill_profile_from_rows(rows)
    return {"profile_id": profile_id, "skills": scores, "assessed_skill_count": sum(x is not None for x in scores.values())}


@router.get("/profiles/{profile_id}/assessments", response_model=AssessmentSnapshot)
def get_assessments(profile_id: str, profile=Depends(require_profile), db: Session = Depends(get_db)):
    rows = ProfileRepository.assessments(db, profile_id)
    return {"profile_id": profile_id, "skills": skill_profile_from_rows(rows)}


@router.get("/profiles/{profile_id}/assessment-history")
def assessment_history(profile_id: str, limit: int = 100, offset: int = 0, profile=Depends(require_profile), db: Session = Depends(get_db)):
    if not 1 <= limit <= 200 or offset < 0:
        raise APIProblem(422, "invalid_pagination", "limit must be 1-200 and offset non-negative.")
    rows = db.scalars(select(SkillAssessment).where(SkillAssessment.profile_id == profile_id)
                      .order_by(SkillAssessment.assessed_at.desc()).limit(limit).offset(offset)).all()
    return {"items": [{"assessment_id": r.assessment_id, "skill_id": r.skill_id, "proficiency": r.proficiency,
                        "source": r.source, "assessed_at": r.assessed_at} for r in rows], "limit": limit, "offset": offset}
