from sqlalchemy import select
from sqlalchemy.orm import Session

from .models import SkillAssessment, StudentProfile


class ProfileRepository:
    """Database operations for profiles and their assessment history."""

    @staticmethod
    def get(db: Session, profile_id: str) -> StudentProfile | None:
        return db.get(StudentProfile, profile_id)

    @staticmethod
    def create(db: Session, profile: StudentProfile) -> StudentProfile:
        db.add(profile)
        db.flush()
        return profile

    @staticmethod
    def delete(db: Session, profile: StudentProfile) -> None:
        db.delete(profile)

    @staticmethod
    def assessments(db: Session, profile_id: str) -> list[SkillAssessment]:
        statement = (select(SkillAssessment)
                     .where(SkillAssessment.profile_id == profile_id)
                     .order_by(SkillAssessment.assessed_at.desc()))
        return list(db.scalars(statement).all())
