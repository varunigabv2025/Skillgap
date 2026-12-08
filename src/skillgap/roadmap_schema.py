"""JSON-safe records shared by roadmap generation and progress tracking."""
from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any

TASK_STATUSES = {"assessment_required", "blocked", "available", "in_progress", "completed", "reassessment_required"}


@dataclass
class AssessmentTask:
    task_id: str
    skill: str
    status: str = "assessment_required"
    evidence_required: bool = True

    def to_dict(self): return asdict(self)


@dataclass
class LearningResourceTask:
    recommendation_id: str
    title: str
    estimated_hours: float | None
    verification_status: str
    explanation: str

    def to_dict(self): return asdict(self)


@dataclass
class PracticalProjectTask:
    recommendation_id: str
    title: str
    estimated_hours: float | None
    readiness: str
    explanation: str

    def to_dict(self): return asdict(self)


@dataclass
class Milestone:
    milestone_id: str
    title: str
    task_ids: list[str]
    completion_criteria: str
    progress_pct: float = 0.0

    def to_dict(self): return asdict(self)


@dataclass
class WeeklySchedule:
    weekly_capacity_hours: float
    sessions: list[dict[str, Any]] = field(default_factory=list)
    estimated_completion_weeks: int = 0

    def to_dict(self): return asdict(self)


@dataclass
class DependencyRelationship:
    prerequisite_task_id: str
    dependent_task_id: str
    dependency_type: str = "mandatory"

    def to_dict(self): return asdict(self)


@dataclass
class ProgressSummary:
    completion_pct: float = 0.0
    completed_tasks: int = 0
    total_tasks: int = 0
    remaining_learning_hours: float = 0.0

    def to_dict(self): return asdict(self)


@dataclass
class RoadmapRevision:
    revision: int
    reason: str
    added_task_ids: list[str] = field(default_factory=list)
    removed_task_ids: list[str] = field(default_factory=list)
    reordered_task_ids: list[str] = field(default_factory=list)

    def to_dict(self): return asdict(self)


@dataclass
class LearningTask:
    task_id: str
    title: str
    task_type: str
    skill: str
    current_assessed_proficiency: float | None
    target_proficiency: float
    estimated_learning_hours: float | None
    priority_score: float
    prerequisite_task_ids: list[str] = field(default_factory=list)
    recommended_resources: list[dict[str, Any]] = field(default_factory=list)
    recommended_projects: list[dict[str, Any]] = field(default_factory=list)
    completion_criteria: list[str] = field(default_factory=list)
    status: str = "available"
    explanation: str = ""

    def __post_init__(self) -> None:
        import math
        if not self.task_id or not self.title or not self.skill:
            raise ValueError("task_id, title, and skill must be non-empty")
        if self.task_type not in {"assessment", "learning", "resource", "project"}:
            raise ValueError(f"unsupported learning task type: {self.task_type}")
        if self.status not in TASK_STATUSES:
            raise ValueError(f"unsupported task status: {self.status}")
        if not math.isfinite(float(self.target_proficiency)) or not 0 <= self.target_proficiency <= 100:
            raise ValueError("target proficiency must be finite and in [0, 100]")
        if self.current_assessed_proficiency is not None and (not math.isfinite(float(self.current_assessed_proficiency)) or not 0 <= self.current_assessed_proficiency <= 100):
            raise ValueError("current assessed proficiency must be null or in [0, 100]")
        if self.estimated_learning_hours is not None and (not math.isfinite(float(self.estimated_learning_hours)) or self.estimated_learning_hours < 0):
            raise ValueError("estimated learning hours must be null or non-negative")

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class LearningRoadmap:
    roadmap_id: str
    student_id: str | None
    target_career: str
    tasks: list[LearningTask]
    milestones: list[dict[str, Any]] = field(default_factory=list)
    weekly_schedule: dict[str, Any] = field(default_factory=dict)
    progress_summary: dict[str, Any] = field(default_factory=dict)
    revisions: list[dict[str, Any]] = field(default_factory=list)
    limitations: list[str] = field(default_factory=list)
    skill_assessments: dict[str, float | None] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return {"roadmap_id": self.roadmap_id, "student_id": self.student_id,
                "target_career": self.target_career, "tasks": [task.to_dict() for task in self.tasks],
                "milestones": self.milestones, "weekly_schedule": self.weekly_schedule,
                "progress_summary": self.progress_summary, "revisions": self.revisions,
                "limitations": self.limitations, "skill_assessments": self.skill_assessments}

    @classmethod
    def from_dict(cls, value: dict[str, Any]) -> "LearningRoadmap":
        return roadmap_from_dict(value)


def roadmap_from_dict(value: dict[str, Any]) -> LearningRoadmap:
    if not isinstance(value, dict) or not isinstance(value.get("tasks"), list):
        raise ValueError("roadmap JSON must be an object containing a task list")
    tasks = []
    for row in value["tasks"]:
        if row.get("status") not in TASK_STATUSES:
            raise ValueError(f"invalid task status for {row.get('task_id')}")
        tasks.append(LearningTask(**row))
    return LearningRoadmap(value["roadmap_id"], value.get("student_id"), value["target_career"], tasks,
                           value.get("milestones", []), value.get("weekly_schedule", {}),
                           value.get("progress_summary", {}), value.get("revisions", []), value.get("limitations", []),
                           value.get("skill_assessments", {}))
