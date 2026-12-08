"""Deterministic prerequisite-respecting weekly greedy scheduler (not optimal)."""
from __future__ import annotations

from datetime import date
from math import ceil
from math import isfinite

from .graph_algorithms import priority_topological_sort


def schedule_tasks(tasks: list[dict], weekly_hours: float, *, target_date: str | date | None = None) -> dict:
    if isinstance(weekly_hours, bool) or not isinstance(weekly_hours, (int, float)) or not isfinite(float(weekly_hours)) or weekly_hours <= 0:
        raise ValueError("weekly_hours must be a positive number")
    if target_date is not None:
        target = date.fromisoformat(target_date) if isinstance(target_date, str) else target_date
        if target < date.today():
            raise ValueError("target_date must not be in the past")
    by_id = {item["task_id"]: item for item in tasks}
    if len(by_id) != len(tasks):
        raise ValueError("task identifiers must be unique")
    graph = {key: [] for key in by_id}
    for task in tasks:
        for prereq in task.get("prerequisite_task_ids", []):
            if prereq not in graph:
                raise ValueError(f"task {task['task_id']} references unknown prerequisite task {prereq}")
            graph[prereq].append(task["task_id"])
    order = priority_topological_sort(graph, {item["task_id"]: item.get("priority_score", 0) for item in tasks})
    schedule, unscheduled = [], []
    week, used = 1, 0.0
    for task_id in order:
        task = by_id[task_id]
        if task.get("status") == "completed":
            continue
        duration = task.get("estimated_learning_hours")
        if duration is None:
            unscheduled.append({"task_id": task_id, "reason": "unknown estimated duration"})
            continue
        if isinstance(duration, bool) or not isinstance(duration, (int, float)) or not isfinite(float(duration)) or duration < 0:
            raise ValueError(f"task {task_id} has invalid estimated duration")
        remaining = float(duration)
        if remaining <= 0:
            continue
        while remaining > 1e-9:
            available = float(weekly_hours) - used
            if available <= 1e-9:
                week, used, available = week + 1, 0.0, float(weekly_hours)
            amount = min(remaining, available)
            schedule.append({"week": week, "task_id": task_id, "skill": task["skill"], "hours": round(amount, 3),
                             "session": len([row for row in schedule if row["task_id"] == task_id]) + 1})
            remaining -= amount
            used += amount
    total = sum(float(item.get("estimated_learning_hours") or 0) for item in tasks if item.get("status") != "completed")
    weeks = max((item["week"] for item in schedule), default=0)
    target_feasible = None
    if target_date is not None:
        target = date.fromisoformat(target_date) if isinstance(target_date, str) else target_date
        available_weeks = max(0, ceil((target - date.today()).days / 7))
        target_feasible = weeks <= available_weeks and not unscheduled
    return {"weekly_capacity_hours": float(weekly_hours), "sessions": schedule, "estimated_total_hours": total,
            "estimated_completion_weeks": weeks, "target_date": target_date.isoformat() if isinstance(target_date, date) else target_date,
            "target_date_feasible": target_feasible, "unscheduled_tasks": unscheduled,
            "limitations": ["Greedy schedule is deterministic, not mathematically optimal.",
                            "Duration estimates are illustrative planning assumptions, not learned predictions."]}
