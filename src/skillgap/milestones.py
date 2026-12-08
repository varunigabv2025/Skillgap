"""Milestones derived from the actual task dependency graph."""
from __future__ import annotations

from collections import defaultdict


def generate_milestones(tasks: list[dict], career: str) -> list[dict]:
    by_skill = defaultdict(list)
    for task in tasks:
        by_skill[task["skill"]].append(task["task_id"])
    milestones = []
    for index, (skill, ids) in enumerate(sorted(by_skill.items()), start=1):
        milestones.append({"milestone_id": f"milestone_{index:02d}_{skill}", "title": f"{skill.replace('_', ' ').title()} objective",
                           "category": "skill_reassessment" if any(next(t for t in tasks if t["task_id"] == i)["task_type"] == "assessment" for i in ids) else "core_career_skills",
                           "career": career, "task_ids": ids,
                           "completion_criteria": "Complete all listed tasks and verify the skill target through an updated assessment.",
                           "progress_pct": 0.0, "status": "incomplete"})
    return milestones


def update_milestone_progress(milestones: list[dict], tasks: list[dict]) -> list[dict]:
    taskmap = {task["task_id"]: task for task in tasks}
    result = []
    for milestone in milestones:
        related = [taskmap[item] for item in milestone["task_ids"] if item in taskmap]
        pct = 100.0 * sum(task["status"] == "completed" for task in related) / len(related) if related else 0.0
        result.append({**milestone, "progress_pct": pct, "status": "completed" if pct == 100 else "in_progress" if pct else "incomplete"})
    return result
