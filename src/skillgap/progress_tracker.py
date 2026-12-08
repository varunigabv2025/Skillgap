"""JSON-backed roadmap activity and assessment progress tracking."""
from __future__ import annotations

import json
import os
import tempfile
from datetime import datetime, timezone
from math import isfinite
from pathlib import Path
from typing import Any

from .analysis_schema import validate_skill_profile
from .milestones import update_milestone_progress
from .roadmap_schema import LearningRoadmap
from .data_validation import SKILLS


class ProgressError(ValueError):
    """Raised for invalid or inconsistent roadmap progress changes."""


def save_progress(roadmap: LearningRoadmap, path: str | Path) -> None:
    destination = Path(path)
    destination.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile("w", encoding="utf-8", dir=destination.parent, delete=False) as handle:
        json.dump(roadmap.to_dict(), handle, indent=2, allow_nan=False)
        handle.write("\n")
        temporary = handle.name
    os.replace(temporary, destination)


def load_progress(path: str | Path) -> LearningRoadmap:
    from .roadmap_schema import roadmap_from_dict
    return roadmap_from_dict(json.loads(Path(path).read_text(encoding="utf-8")))


def update_task_status(roadmap: LearningRoadmap, task_id: str, status: str, *, skill_scores: dict[str, Any] | None = None) -> LearningRoadmap:
    allowed = {"in_progress", "completed"}
    if status not in allowed:
        raise ProgressError(f"status update must be one of {sorted(allowed)}")
    taskmap = {task.task_id: task for task in roadmap.tasks}
    if task_id not in taskmap:
        raise ProgressError(f"unknown task id: {task_id}")
    task = taskmap[task_id]
    if task.status == "completed":
        raise ProgressError("completed tasks are immutable; use reassessment to revise skill readiness")
    if status == "in_progress" and task.status not in {"available", "assessment_required"}:
        raise ProgressError(f"task in status '{task.status}' cannot be started")
    if status == "completed":
        profile = validate_skill_profile(skill_scores or {})
        if profile[task.skill] is None or profile[task.skill] < task.target_proficiency:
            raise ProgressError("learning completion requires an updated verified assessment meeting the task target")
        incomplete = [dependency for dependency in task.prerequisite_task_ids
                      if taskmap[dependency].status != "completed"]
        if incomplete:
            raise ProgressError(f"task prerequisites are not complete: {', '.join(incomplete)}")
        roadmap.progress_summary["verified_skill_scores"] = {key: value for key, value in profile.items() if value is not None}
        roadmap.skill_assessments.update({key: value for key, value in profile.items() if value is not None})
        if task.task_type == "assessment" and profile[task.skill] is None:
            raise ProgressError("assessment task requires a recorded score")
    task.status = status
    if status == "completed":
        _refresh_statuses(roadmap, skill_scores or {})
    _refresh_summary(roadmap)
    roadmap.milestones = update_milestone_progress(roadmap.milestones, [item.to_dict() for item in roadmap.tasks])
    roadmap.revisions.append({"revision": len(roadmap.revisions) + 1, "reason": f"task {task_id} status changed to {status}",
                              "at_utc": datetime.now(timezone.utc).isoformat()})
    return roadmap


def record_activity_completion(roadmap: LearningRoadmap, activity_id: str, *, activity_type: str, learning_hours: float = 0.0) -> LearningRoadmap:
    if (not isinstance(activity_id, str) or not activity_id.strip() or activity_type not in {"resource", "project"}
            or isinstance(learning_hours, bool) or not isinstance(learning_hours, (int, float))
            or not isfinite(float(learning_hours)) or learning_hours < 0):
        raise ProgressError("activity_type must be resource/project and learning_hours non-negative")
    history = roadmap.progress_summary.setdefault("activity_history", [])
    if any(item["activity_id"] == activity_id for item in history):
        raise ProgressError(f"activity already recorded: {activity_id}")
    history.append({"activity_id": activity_id, "activity_type": activity_type,
                    "learning_hours": float(learning_hours), "at_utc": datetime.now(timezone.utc).isoformat(),
                    "proficiency_verified": False})
    _refresh_summary(roadmap)
    return roadmap


def reassess_skill(roadmap: LearningRoadmap, skill: str, score: float) -> LearningRoadmap:
    if skill not in SKILLS or isinstance(score, bool) or not isinstance(score, (int, float)) or not isfinite(float(score)) or not 0 <= score <= 100:
        raise ProgressError("skill score must be between 0 and 100")
    profile = roadmap.progress_summary.setdefault("verified_skill_scores", {})
    profile[skill] = float(score)
    roadmap.skill_assessments[skill] = float(score)
    for task in roadmap.tasks:
        if task.skill == skill:
            if task.task_type == "assessment":
                task.status = "completed"
            elif score >= task.target_proficiency:
                task.status = "completed"
            elif task.status == "completed":
                task.status = "reassessment_required"
            else:
                task.status = "available" if not task.prerequisite_task_ids else "blocked"
    _refresh_statuses(roadmap, profile)
    _refresh_summary(roadmap)
    roadmap.milestones = update_milestone_progress(roadmap.milestones, [item.to_dict() for item in roadmap.tasks])
    roadmap.revisions.append({"revision": len(roadmap.revisions) + 1, "reason": f"skill reassessment recorded for {skill}",
                              "skill": skill, "score": float(score), "at_utc": datetime.now(timezone.utc).isoformat()})
    return roadmap


def _refresh_statuses(roadmap, scores):
    for task in roadmap.tasks:
        if task.status in {"completed", "in_progress", "assessment_required", "reassessment_required"}:
            continue
        task.status = "available" if all(next((item.status == "completed" for item in roadmap.tasks if item.task_id == dep), False)
                                         for dep in task.prerequisite_task_ids) else "blocked"


def _refresh_summary(roadmap):
    total = len(roadmap.tasks)
    completed = sum(task.status == "completed" for task in roadmap.tasks)
    roadmap.progress_summary.update({"completion_pct": 100.0 * completed / total if total else 100.0,
        "completed_tasks": completed, "total_tasks": total,
        "remaining_learning_hours": sum(task.estimated_learning_hours or 0 for task in roadmap.tasks if task.status != "completed"),
        "available_next_tasks": [task.task_id for task in roadmap.tasks if task.status in {"available", "assessment_required"}],
        "blocked_tasks": [task.task_id for task in roadmap.tasks if task.status == "blocked"],
        "recorded_learning_hours": sum(item.get("learning_hours", 0) for item in roadmap.progress_summary.get("activity_history", [])),
        "progress_history": roadmap.revisions})
