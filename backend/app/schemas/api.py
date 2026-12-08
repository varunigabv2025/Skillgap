from datetime import datetime
from typing import Any
import math

from pydantic import BaseModel, ConfigDict, Field, field_validator

from src.skillgap.data_validation import CAREERS, SKILLS


class StrictModel(BaseModel):
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)


class ProfileCreate(StrictModel):
    display_name: str | None = Field(default=None, max_length=100)


class ProfilePatch(StrictModel):
    display_name: str | None = Field(default=None, max_length=100)


class ProfileCreated(BaseModel):
    profile_id: str
    display_name: str | None
    access_token: str
    created_at: datetime


class ProfileDetails(BaseModel):
    profile_id: str
    display_name: str | None
    created_at: datetime | None = None
    updated_at: datetime | None = None


class AssessmentSnapshot(BaseModel):
    profile_id: str
    skills: dict[str, float | None]
    assessed_skill_count: int | None = None


class AssessmentPut(StrictModel):
    skills: dict[str, float | None]
    source: str = Field(default="self_report", max_length=40)

    @field_validator("skills", mode="before")
    @classmethod
    def validate_skills(cls, values):
        if not isinstance(values, dict):
            raise ValueError("skills must be an object mapping skill identifiers to scores")
        unknown = set(values) - set(SKILLS)
        if unknown:
            raise ValueError(f"unsupported skills: {', '.join(sorted(unknown))}")
        if not values:
            raise ValueError("at least one skill must be provided")
        for skill, score in values.items():
            if score is not None and (isinstance(score, bool) or not isinstance(score, (int, float))
                                      or not math.isfinite(score) or not 0 <= score <= 100):
                raise ValueError(f"{skill} must be null or a finite number from 0 to 100")
        return values


class PredictionRequest(StrictModel):
    profile_id: str
    skills: dict[str, float | None] | None = None

    @field_validator("skills", mode="before")
    @classmethod
    def validate_profile_skills(cls, values):
        if values is None:
            return values
        return AssessmentPut.validate_skills(values)


class ExplainRequest(StrictModel):
    profile_id: str
    skills: dict[str, float | None] | None = None
    target_career: str | None = None

    @field_validator("skills", mode="before")
    @classmethod
    def validate_profile_skills(cls, values):
        if values is None:
            return values
        return AssessmentPut.validate_skills(values)


class BatchPredictionRequest(StrictModel):
    profiles: list[PredictionRequest] = Field(min_length=1, max_length=128)


class CareerRequest(StrictModel):
    profile_id: str
    career: str

    @field_validator("career")
    @classmethod
    def validate_career(cls, value):
        if value not in CAREERS:
            raise ValueError("unsupported career")
        return value


class RecommendationRequest(CareerRequest):
    top_k: int = Field(default=5, ge=1, le=20)
    resource_type: str | None = None
    difficulty: str | None = None
    available_hours: float | None = Field(default=None, gt=0, le=1000)
    preferred_skills: list[str] = Field(default_factory=list, max_length=10)


class RoadmapRequest(CareerRequest):
    weekly_hours: float = Field(default=6, gt=0, le=80)


class TaskPatch(StrictModel):
    status: str


class Reassessment(StrictModel):
    skill_id: str
    proficiency: float = Field(ge=0, le=100)


class ErrorResponse(BaseModel):
    error: dict[str, Any]
