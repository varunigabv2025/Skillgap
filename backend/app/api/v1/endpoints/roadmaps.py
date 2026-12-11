from uuid import uuid4

from fastapi import APIRouter, Depends, Header, Request
from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.app.database import get_db
from backend.app.exceptions import APIProblem
from backend.app.models import (CareerGoal, LearningRoadmap, ProgressEvent, RoadmapRevision,
                                RoadmapTask, SkillAssessment)
from backend.app.schemas.api import CareerRequest, Reassessment, RoadmapRequest, TaskPatch
from backend.app.security import require_profile, token_hash
from backend.app.services.intelligence import require_static_data, serialize_roadmap, skill_profile_from_rows
from src.skillgap.data_validation import SKILLS

router = APIRouter(prefix="/api/v1", tags=["Roadmaps and progress"])


def _roadmap_owned(roadmap_id: str, access_token: str | None, db: Session):
    if not access_token or not access_token.strip():
        raise APIProblem(401, "profile_access_required", "A profile access token is required.")
    roadmap = db.get(LearningRoadmap, roadmap_id)
    if roadmap is None:
        raise APIProblem(404, "roadmap_not_found", "Roadmap was not found.")
    import secrets
    if not secrets.compare_digest(roadmap.profile.token_hash, token_hash(access_token)):
        raise APIProblem(404, "roadmap_not_found", "Roadmap was not found or access was denied.")
    return roadmap


def _skills(db, profile_id):
    rows = db.scalars(select(SkillAssessment).where(SkillAssessment.profile_id == profile_id)).all()
    return skill_profile_from_rows(rows)


def _save_tasks(db, roadmap_row, planned):
    source_to_saved = {task.task_id: str(uuid4()) for task in planned.tasks}
    for order, task in enumerate(planned.tasks):
        saved = RoadmapTask(task_id=source_to_saved[task.task_id], roadmap_id=roadmap_row.roadmap_id,
            task_type=task.task_type, skill_id=task.skill, title=task.title,
            estimated_hours=task.estimated_learning_hours, status=task.status,
            completion_criteria=task.completion_criteria, task_order=order,
            payload={**task.to_dict(), "planner_task_id": task.task_id})
        db.add(saved)
    db.flush()
    task_rows = {row.payload.get("planner_task_id"): row for row in db.scalars(
        select(RoadmapTask).where(RoadmapTask.roadmap_id == roadmap_row.roadmap_id)).all()}
    from backend.app.models import TaskDependency
    for task in planned.tasks:
        for prereq in task.prerequisite_task_ids:
            if prereq in task_rows and task.task_id in task_rows:
                db.add(TaskDependency(task_id=task_rows[task.task_id].task_id,
                                      prerequisite_task_id=task_rows[prereq].task_id))
    return task_rows


def _persisted_snapshot(roadmap_row, planned, task_rows):
    """Return engine output with every exposed identifier mapped to persisted rows."""
    snapshot = planned.to_dict()
    planner_to_database_id = {planner_id: task.task_id for planner_id, task in task_rows.items()}
    snapshot["roadmap_id"] = roadmap_row.roadmap_id
    snapshot["student_id"] = roadmap_row.profile_id
    for task in snapshot.get("tasks", []):
        task["task_id"] = planner_to_database_id[task["task_id"]]
        task["prerequisite_task_ids"] = [planner_to_database_id[item]
                                         for item in task.get("prerequisite_task_ids", [])
                                         if item in planner_to_database_id]
    for milestone in snapshot.get("milestones", []):
        milestone["task_ids"] = [planner_to_database_id[item] for item in milestone.get("task_ids", [])
                                  if item in planner_to_database_id]
    schedule = snapshot.get("weekly_schedule", {})
    for session in schedule.get("sessions", []):
        if session.get("task_id") in planner_to_database_id:
            session["task_id"] = planner_to_database_id[session["task_id"]]
    for task in schedule.get("unscheduled_tasks", []):
        if task.get("task_id") in planner_to_database_id:
            task["task_id"] = planner_to_database_id[task["task_id"]]
    return snapshot


@router.post("/roadmaps", status_code=201)
def create_roadmap(body: RoadmapRequest, request: Request, x_profile_token: str | None = Header(default=None), db: Session = Depends(get_db)):
    from backend.app.api.v1.endpoints.intelligence import _authorized
    profile = _authorized(body.profile_id, x_profile_token, db)
    career_goal = CareerGoal(profile_id=body.profile_id, target_career=body.career)
    planned = serialize_roadmap(_skills(db, body.profile_id), body.career, require_static_data(request)["graph"],
                               body.weekly_hours, body.profile_id)
    db.add(career_goal); db.flush()
    row = LearningRoadmap(profile_id=body.profile_id, career_goal_id=career_goal.goal_id,
        weekly_capacity_hours=body.weekly_hours,
        estimated_duration_weeks=planned.weekly_schedule.get("estimated_completion_weeks", 0),
        target_career=body.career, snapshot=planned.to_dict())
    db.add(row); db.flush()
    task_rows = _save_tasks(db, row, planned)
    row.snapshot = _persisted_snapshot(row, planned, task_rows)
    db.add(ProgressEvent(profile_id=body.profile_id, roadmap_id=row.roadmap_id,
        event_type="roadmap_created", payload={"version": 1, "task_count": len(planned.tasks)}))
    db.commit()
    return {**row.snapshot, "roadmap_id": row.roadmap_id, "version": row.version}


@router.get("/roadmaps/{roadmap_id}")
def get_roadmap(roadmap_id: str, x_profile_token: str | None = Header(default=None), db: Session = Depends(get_db)):
    row = _roadmap_owned(roadmap_id, x_profile_token, db)
    return {**row.snapshot, "roadmap_id": row.roadmap_id, "profile_id": row.profile_id,
            "version": row.version, "weekly_capacity_hours": row.weekly_capacity_hours,
            "target_career": row.target_career}


@router.get("/profiles/{profile_id}/roadmaps")
def profile_roadmaps(profile_id: str, profile=Depends(require_profile), db: Session = Depends(get_db)):
    rows = db.scalars(select(LearningRoadmap).where(LearningRoadmap.profile_id == profile_id)
                      .order_by(LearningRoadmap.created_at.desc()).limit(100)).all()
    return {"items": [{"roadmap_id": row.roadmap_id, "target_career": row.target_career,
                       "version": row.version, "status": row.status, "created_at": row.created_at} for row in rows]}


@router.get("/roadmaps/{roadmap_id}/tasks")
def tasks(roadmap_id: str, x_profile_token: str | None = Header(default=None), db: Session = Depends(get_db)):
    row = _roadmap_owned(roadmap_id, x_profile_token, db)
    return {"items": [{"task_id": task.task_id, "task_type": task.task_type, "skill_id": task.skill_id,
        "title": task.title, "estimated_hours": task.estimated_hours, "status": task.status,
        "completion_criteria": task.completion_criteria, "order": task.task_order, "payload": task.payload}
        for task in row.tasks]}


@router.get("/roadmaps/{roadmap_id}/schedule")
def schedule(roadmap_id: str, x_profile_token: str | None = Header(default=None), db: Session = Depends(get_db)):
    return _roadmap_owned(roadmap_id, x_profile_token, db).snapshot.get("weekly_schedule", {})


@router.get("/roadmaps/{roadmap_id}/milestones")
def milestones(roadmap_id: str, x_profile_token: str | None = Header(default=None), db: Session = Depends(get_db)):
    return {"items": _roadmap_owned(roadmap_id, x_profile_token, db).snapshot.get("milestones", [])}


@router.get("/roadmaps/{roadmap_id}/next-tasks")
def next_tasks(roadmap_id: str, x_profile_token: str | None = Header(default=None), db: Session = Depends(get_db)):
    row = _roadmap_owned(roadmap_id, x_profile_token, db)
    return {"items": [{"task_id": t.task_id, "title": t.title, "skill_id": t.skill_id, "status": t.status}
                       for t in row.tasks if t.status in {"available", "assessment_required"}]}


@router.patch("/roadmaps/{roadmap_id}/tasks/{task_id}")
def update_task(roadmap_id: str, task_id: str, body: TaskPatch, x_profile_token: str | None = Header(default=None), db: Session = Depends(get_db)):
    row = _roadmap_owned(roadmap_id, x_profile_token, db)
    task = db.get(RoadmapTask, task_id)
    if task is None or task.roadmap_id != row.roadmap_id:
        raise APIProblem(404, "task_not_found", "Task was not found.")
    if body.status not in {"in_progress", "completed"}:
        raise APIProblem(422, "invalid_task_status", "Task status must be in_progress or completed.")
    if task.status == "completed":
        raise APIProblem(409, "task_immutable", "Completed tasks cannot be reopened.")
    if body.status == "in_progress" and task.status not in {"available", "assessment_required"}:
        raise APIProblem(409, "invalid_task_transition", "Task is not currently available.")
    if body.status == "completed":
        profile = _skills(db, row.profile_id)
        if profile.get(task.skill_id) is None or profile[task.skill_id] < float(task.payload.get("target_proficiency", 101)):
            raise APIProblem(409, "assessment_required", "An explicit reassessment meeting the task target is required before completion.")
        from backend.app.models import TaskDependency
        deps = db.scalars(select(TaskDependency).where(TaskDependency.task_id == task_id)).all()
        if any(db.get(RoadmapTask, dep.prerequisite_task_id).status != "completed" for dep in deps):
            raise APIProblem(409, "prerequisites_incomplete", "Complete prerequisite tasks first.")
    previous = task.status; task.status = body.status
    db.add(ProgressEvent(profile_id=row.profile_id, roadmap_id=row.roadmap_id, task_id=task_id,
        event_type="task_status_changed", payload={"from": previous, "to": body.status}))
    db.commit()
    return {"task_id": task.task_id, "status": task.status}


@router.post("/roadmaps/{roadmap_id}/reassessments")
def reassess(roadmap_id: str, body: Reassessment, x_profile_token: str | None = Header(default=None), db: Session = Depends(get_db)):
    row = _roadmap_owned(roadmap_id, x_profile_token, db)
    if body.skill_id not in SKILLS:
        raise APIProblem(422, "unsupported_skill", "Unsupported skill identifier.")
    db.add(SkillAssessment(profile_id=row.profile_id, skill_id=body.skill_id,
                           proficiency=body.proficiency, source="reassessment"))
    db.add(ProgressEvent(profile_id=row.profile_id, roadmap_id=row.roadmap_id,
        event_type="skill_reassessed", payload={"skill_id": body.skill_id, "proficiency": body.proficiency}))
    db.commit()
    return {"roadmap_id": row.roadmap_id, "skill_id": body.skill_id, "proficiency": body.proficiency,
            "mastery_inferred": False}


@router.get("/roadmaps/{roadmap_id}/progress")
def progress(roadmap_id: str, x_profile_token: str | None = Header(default=None), db: Session = Depends(get_db)):
    row = _roadmap_owned(roadmap_id, x_profile_token, db)
    total = len(row.tasks); completed = sum(task.status == "completed" for task in row.tasks)
    return {"roadmap_id": row.roadmap_id, "completed_tasks": completed, "total_tasks": total,
            "completion_pct": 100 * completed / total if total else 0}


@router.get("/roadmaps/{roadmap_id}/progress-history")
def progress_history(roadmap_id: str, x_profile_token: str | None = Header(default=None), db: Session = Depends(get_db)):
    row = _roadmap_owned(roadmap_id, x_profile_token, db)
    events = db.scalars(select(ProgressEvent).where(ProgressEvent.roadmap_id == row.roadmap_id)
                        .order_by(ProgressEvent.created_at)).all()
    return {"items": [{"event_id": e.event_id, "event_type": e.event_type, "payload": e.payload,
                        "created_at": e.created_at} for e in events]}


@router.post("/roadmaps/{roadmap_id}/revise")
def revise(roadmap_id: str, body: Reassessment, request: Request, x_profile_token: str | None = Header(default=None), db: Session = Depends(get_db)):
    row = _roadmap_owned(roadmap_id, x_profile_token, db)
    if body.skill_id not in SKILLS:
        raise APIProblem(422, "unsupported_skill", "Unsupported skill identifier.")
    graph = require_static_data(request)["graph"]
    db.add(SkillAssessment(profile_id=row.profile_id, skill_id=body.skill_id,
                           proficiency=body.proficiency, source="reassessment"))
    db.flush()
    profile = _skills(db, row.profile_id)
    # Keep the current learning target; the API body supplies a newly observed score.
    profile[body.skill_id] = body.proficiency
    previous = row.version; new_version = previous + 1
    old_planner_tasks = list(row.snapshot.get("tasks", []))
    planned = serialize_roadmap(profile, row.target_career, graph,
        row.weekly_capacity_hours, row.profile_id, previous_tasks=old_planner_tasks)
    row.snapshot = planned.to_dict(); row.version = new_version
    row.estimated_duration_weeks = planned.weekly_schedule.get("estimated_completion_weeks", 0)
    db.query(RoadmapTask).filter(RoadmapTask.roadmap_id == row.roadmap_id).delete(synchronize_session=False)
    task_rows = _save_tasks(db, row, planned)
    row.snapshot = _persisted_snapshot(row, planned, task_rows)
    db.add(RoadmapRevision(roadmap_id=row.roadmap_id, previous_version=previous, new_version=new_version,
        reason=f"reassessment: {body.skill_id}", summary={"skill_id": body.skill_id, "proficiency": body.proficiency}))
    db.add(ProgressEvent(profile_id=row.profile_id, roadmap_id=row.roadmap_id,
        event_type="roadmap_revised", payload={"version": new_version, "skill_id": body.skill_id}))
    db.commit()
    return {"roadmap_id": row.roadmap_id, "version": row.version, "roadmap": row.snapshot}


@router.get("/roadmaps/{roadmap_id}/revisions")
def revisions(roadmap_id: str, x_profile_token: str | None = Header(default=None), db: Session = Depends(get_db)):
    row = _roadmap_owned(roadmap_id, x_profile_token, db)
    rows = db.scalars(select(RoadmapRevision).where(RoadmapRevision.roadmap_id == roadmap_id)
                      .order_by(RoadmapRevision.created_at)).all()
    return {"items": [{"previous_version": r.previous_version, "new_version": r.new_version,
                       "reason": r.reason, "summary": r.summary, "created_at": r.created_at} for r in rows]}
