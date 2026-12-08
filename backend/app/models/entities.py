from datetime import datetime, timezone
from uuid import uuid4

from sqlalchemy import (CheckConstraint, DateTime, ForeignKey, Index, Integer, JSON,
                        String, Text, UniqueConstraint)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from ..database import Base


def new_id() -> str:
    return str(uuid4())


def now_utc() -> datetime:
    return datetime.now(timezone.utc)


class StudentProfile(Base):
    __tablename__ = "student_profiles"
    profile_id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    display_name: Mapped[str | None] = mapped_column(String(100))
    token_hash: Mapped[str] = mapped_column(String(64), nullable=False, unique=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now_utc, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now_utc, onupdate=now_utc, nullable=False)
    assessments: Mapped[list["SkillAssessment"]] = relationship(cascade="all, delete-orphan")
    goals: Mapped[list["CareerGoal"]] = relationship(cascade="all, delete-orphan")
    roadmaps: Mapped[list["LearningRoadmap"]] = relationship(back_populates="profile", cascade="all, delete-orphan")
    predictions: Mapped[list["CareerPrediction"]] = relationship(cascade="all, delete-orphan")
    gap_analyses: Mapped[list["SkillGapAnalysis"]] = relationship(cascade="all, delete-orphan")
    progress_events: Mapped[list["ProgressEvent"]] = relationship(cascade="all, delete-orphan")


class SkillAssessment(Base):
    __tablename__ = "skill_assessments"
    __table_args__ = (CheckConstraint("proficiency >= 0 AND proficiency <= 100", name="ck_assessment_proficiency"),
                      Index("ix_assessment_profile_skill_time", "profile_id", "skill_id", "assessed_at"))
    assessment_id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    profile_id: Mapped[str] = mapped_column(ForeignKey("student_profiles.profile_id", ondelete="CASCADE"), nullable=False)
    skill_id: Mapped[str] = mapped_column(String(64), nullable=False)
    proficiency: Mapped[float | None] = mapped_column(nullable=True)
    source: Mapped[str] = mapped_column(String(40), default="self_report", nullable=False)
    assessed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now_utc, nullable=False)


class CareerGoal(Base):
    __tablename__ = "career_goals"
    goal_id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    profile_id: Mapped[str] = mapped_column(ForeignKey("student_profiles.profile_id", ondelete="CASCADE"), nullable=False, index=True)
    target_career: Mapped[str] = mapped_column(String(120), nullable=False)
    status: Mapped[str] = mapped_column(String(24), default="active", nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now_utc, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now_utc, onupdate=now_utc, nullable=False)


class CareerPrediction(Base):
    __tablename__ = "career_predictions"
    prediction_id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    profile_id: Mapped[str] = mapped_column(ForeignKey("student_profiles.profile_id", ondelete="CASCADE"), nullable=False, index=True)
    model_version: Mapped[str] = mapped_column(String(80), nullable=False)
    assessment_snapshot: Mapped[dict] = mapped_column(JSON, nullable=False)
    predicted_profile: Mapped[str] = mapped_column(String(120), nullable=False)
    class_scores: Mapped[list] = mapped_column(JSON, default=list, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now_utc, nullable=False)


class SkillGapAnalysis(Base):
    __tablename__ = "skill_gap_analyses"
    analysis_id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    profile_id: Mapped[str] = mapped_column(ForeignKey("student_profiles.profile_id", ondelete="CASCADE"), nullable=False, index=True)
    target_career: Mapped[str] = mapped_column(String(120), nullable=False)
    skill_coverage: Mapped[float | None] = mapped_column()
    assessment_completeness: Mapped[float] = mapped_column(nullable=False)
    result: Mapped[dict] = mapped_column(JSON, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now_utc, nullable=False)


class LearningRoadmap(Base):
    __tablename__ = "learning_roadmaps"
    __table_args__ = (CheckConstraint("weekly_capacity_hours > 0", name="ck_roadmap_weekly_capacity"),)
    roadmap_id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    profile_id: Mapped[str] = mapped_column(ForeignKey("student_profiles.profile_id", ondelete="CASCADE"), nullable=False, index=True)
    career_goal_id: Mapped[str | None] = mapped_column(ForeignKey("career_goals.goal_id", ondelete="SET NULL"))
    version: Mapped[int] = mapped_column(Integer, default=1, nullable=False)
    weekly_capacity_hours: Mapped[float] = mapped_column(nullable=False)
    estimated_duration_weeks: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    status: Mapped[str] = mapped_column(String(24), default="active", nullable=False)
    target_career: Mapped[str] = mapped_column(String(120), nullable=False)
    snapshot: Mapped[dict] = mapped_column(JSON, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now_utc, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now_utc, onupdate=now_utc, nullable=False)
    profile: Mapped["StudentProfile"] = relationship(back_populates="roadmaps")
    tasks: Mapped[list["RoadmapTask"]] = relationship(cascade="all, delete-orphan", order_by="RoadmapTask.task_order")


class RoadmapTask(Base):
    __tablename__ = "roadmap_tasks"
    __table_args__ = (UniqueConstraint("roadmap_id", "task_order", name="uq_roadmap_task_order"),)
    task_id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    roadmap_id: Mapped[str] = mapped_column(ForeignKey("learning_roadmaps.roadmap_id", ondelete="CASCADE"), nullable=False, index=True)
    task_type: Mapped[str] = mapped_column(String(24), nullable=False)
    skill_id: Mapped[str] = mapped_column(String(64), nullable=False)
    title: Mapped[str] = mapped_column(String(240), nullable=False)
    estimated_hours: Mapped[float | None] = mapped_column()
    status: Mapped[str] = mapped_column(String(32), default="available", nullable=False)
    completion_criteria: Mapped[list] = mapped_column(JSON, default=list, nullable=False)
    task_order: Mapped[int] = mapped_column(Integer, nullable=False)
    payload: Mapped[dict] = mapped_column(JSON, default=dict, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now_utc, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now_utc, onupdate=now_utc, nullable=False)


class TaskDependency(Base):
    __tablename__ = "task_dependencies"
    dependency_id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    task_id: Mapped[str] = mapped_column(ForeignKey("roadmap_tasks.task_id", ondelete="CASCADE"), nullable=False)
    prerequisite_task_id: Mapped[str] = mapped_column(ForeignKey("roadmap_tasks.task_id", ondelete="CASCADE"), nullable=False)
    dependency_type: Mapped[str] = mapped_column(String(24), default="mandatory", nullable=False)


class ProgressEvent(Base):
    __tablename__ = "progress_events"
    event_id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    profile_id: Mapped[str] = mapped_column(ForeignKey("student_profiles.profile_id", ondelete="CASCADE"), nullable=False, index=True)
    roadmap_id: Mapped[str | None] = mapped_column(ForeignKey("learning_roadmaps.roadmap_id", ondelete="CASCADE"), index=True)
    task_id: Mapped[str | None] = mapped_column(ForeignKey("roadmap_tasks.task_id", ondelete="SET NULL"))
    event_type: Mapped[str] = mapped_column(String(48), nullable=False)
    payload: Mapped[dict] = mapped_column(JSON, default=dict, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now_utc, nullable=False)


class RoadmapRevision(Base):
    __tablename__ = "roadmap_revisions"
    revision_id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    roadmap_id: Mapped[str] = mapped_column(ForeignKey("learning_roadmaps.roadmap_id", ondelete="CASCADE"), nullable=False, index=True)
    previous_version: Mapped[int] = mapped_column(Integer, nullable=False)
    new_version: Mapped[int] = mapped_column(Integer, nullable=False)
    reason: Mapped[str] = mapped_column(String(240), nullable=False)
    summary: Mapped[dict] = mapped_column(JSON, default=dict, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now_utc, nullable=False)
