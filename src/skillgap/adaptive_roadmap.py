"""Rule-based roadmap recalculation while retaining compatible progress."""
from __future__ import annotations

from .roadmap import generate_roadmap
from .roadmap_explanations import explain_revision


def revise_roadmap(previous, profile, career, *, reason: str, graph, **kwargs):
    if not reason or not reason.strip():
        raise ValueError("revision reason is required")
    old = {task.task_id: task.to_dict() for task in previous.tasks}
    kwargs.pop("student_id", None)
    activity_history = previous.progress_summary.get("activity_history", [])
    completed_activities = [item["activity_id"] for item in activity_history]
    revised = generate_roadmap(profile, career, graph=graph, student_id=previous.student_id,
                               completed_activities=completed_activities, previous_tasks=list(old.values()), **kwargs)
    new_ids = {task.task_id for task in revised.tasks}
    old_ids = set(old)
    added, removed = sorted(new_ids - old_ids), sorted(old_ids - new_ids)
    prior_order = [task.task_id for task in previous.tasks if task.task_id in new_ids]
    new_order = [task.task_id for task in revised.tasks if task.task_id in old_ids]
    reordered = [task_id for index, task_id in enumerate(new_order) if index >= len(prior_order) or prior_order[index] != task_id]
    movement_reasons = []
    for task_id in reordered:
        old_dependencies = old.get(task_id, {}).get("prerequisite_task_ids", [])
        new_dependencies = next((task.prerequisite_task_ids for task in revised.tasks if task.task_id == task_id), [])
        movement_reasons.append({"task_id": task_id, "reason": "mandatory prerequisites changed" if old_dependencies != new_dependencies
                                else "eligible-task priority was reapplied within prerequisite-safe order",
                                "previous_prerequisite_task_ids": old_dependencies,
                                "current_prerequisite_task_ids": new_dependencies})
    for task in revised.tasks:
        prior = old.get(task.task_id)
        if prior and prior["status"] == "completed" and task.status != "completed":
            task.status = "completed"
    archived = list(previous.progress_summary.get("archived_completed_tasks", []))
    archived_ids = {item["task_id"] for item in archived}
    for task_id in sorted(old_ids - new_ids):
        prior = old[task_id]
        if prior.get("status") == "completed" and task_id not in archived_ids:
            archived.append(prior)
    revised.revisions = list(previous.revisions) + [{"revision": len(previous.revisions) + 1, "reason": reason,
        "added_task_ids": added, "removed_task_ids": removed, "reordered_task_ids": reordered,
        "task_movement_reasons": movement_reasons,
        "explanation": explain_revision(reason, added, removed, reordered)}]
    revised.progress_summary = {**previous.progress_summary, "completion_pct": 100.0 * sum(t.status == "completed" for t in revised.tasks) / len(revised.tasks) if revised.tasks else 100.0,
        "completed_tasks": sum(t.status == "completed" for t in revised.tasks), "total_tasks": len(revised.tasks),
        "preserved_completed_task_ids": sorted({item["task_id"] for item in archived} | {task.task_id for task in revised.tasks if old.get(task.task_id, {}).get("status") == "completed"}),
        "archived_completed_tasks": archived}
    revised.progress_summary["activity_history"] = activity_history
    return revised
