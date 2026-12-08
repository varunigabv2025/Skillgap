"""Rule-based integrity checks and descending-gap baseline comparison."""
from __future__ import annotations

from collections import Counter

from .prerequisite_graph import MANDATORY, validate_prerequisite_graph


def evaluate_roadmap(roadmap, graph, gap_analysis=None) -> dict:
    validate_prerequisite_graph(graph)
    tasks = roadmap.tasks
    index = {task.task_id: i for i, task in enumerate(tasks)}
    violations = []
    for task in tasks:
        for dep in task.prerequisite_task_ids:
            if dep in index and index[dep] >= index[task.task_id]:
                violations.append({"type": "task_order", "prerequisite": dep, "dependent": task.task_id})
    skill_ids = {task.skill for task in tasks if task.task_type in {"learning", "assessment"}}
    missing_prereqs = []
    prerequisite_count = 0
    prerequisite_covered = 0
    for task in tasks:
        if task.task_type != "learning":
            continue
        for prerequisite in graph.predecessors(task.skill):
            edge = graph.edges[prerequisite, task.skill]
            if edge["type"] != MANDATORY:
                continue
            score = roadmap.skill_assessments.get(prerequisite)
            if score is not None and score >= edge["minimum_proficiency"]:
                continue
            prerequisite_count += 1
            if prerequisite in skill_ids:
                prerequisite_covered += 1
            else:
                missing_prereqs.append({"prerequisite": prerequisite, "dependent": task.skill,
                                        "required_proficiency": edge["minimum_proficiency"], "assessed_proficiency": score})
    weekly = Counter()
    for session in roadmap.weekly_schedule.get("sessions", []):
        weekly[session["week"]] += session["hours"]
    capacity = roadmap.weekly_schedule.get("weekly_capacity_hours", 0)
    capacity_violations = [week for week, hours in weekly.items() if hours > capacity + 1e-6]
    activities = [item.get("recommendation_id") for task in tasks for item in task.recommended_resources + task.recommended_projects]
    activity_duplicates = sorted(item for item, count in Counter(i for i in activities if i).items() if count > 1)
    target_skills = set(gap_analysis.identified_skill_gaps) | set(gap_analysis.unassessed_skills) if gap_analysis else skill_ids
    target_coverage = len(target_skills & skill_ids) / len(target_skills) if target_skills else 1.0
    prerequisite_coverage = prerequisite_covered / prerequisite_count if prerequisite_count else 1.0
    # Baseline is simple descending weighted gap order; measure broken skill-level dependencies.
    priorities = {task.skill: task.priority_score for task in tasks if task.task_type == "learning"}
    baseline = sorted(priorities, key=lambda skill: (-priorities[skill], skill))
    baseline_index = {skill: i for i, skill in enumerate(baseline)}
    baseline_violations = sum(1 for dependent in baseline for prerequisite in graph.predecessors(dependent)
                              if graph.edges[prerequisite, dependent]["type"] == MANDATORY and prerequisite in baseline_index
                              and baseline_index[prerequisite] > baseline_index[dependent])
    baseline_tasks = sorted((task for task in tasks if task.task_type == "learning"),
                            key=lambda task: (-task.priority_score, task.skill))
    baseline_sessions, baseline_week, baseline_used = [], 1, 0.0
    for task in baseline_tasks:
        remaining = task.estimated_learning_hours
        if remaining is None:
            continue
        while remaining > 1e-9:
            available = max(0.0, capacity - baseline_used)
            if available <= 1e-9:
                baseline_week, baseline_used, available = baseline_week + 1, 0.0, capacity
            amount = min(remaining, available)
            baseline_sessions.append({"week": baseline_week, "task_id": task.task_id, "hours": amount})
            remaining -= amount
            baseline_used += amount
    baseline_weekly = Counter()
    for session in baseline_sessions:
        baseline_weekly[session["week"]] += session["hours"]
    baseline_capacity_violations = sum(hours > capacity + 1e-6 for hours in baseline_weekly.values())
    return {"graph_valid": True, "mandatory_dependency_violations": len(violations), "dependency_violations": violations,
            "missing_prerequisite_tasks": missing_prereqs, "target_skill_coverage": target_coverage,
            "prerequisite_skill_coverage": prerequisite_coverage,
            "weekly_capacity_violations": len(capacity_violations), "duplicate_activities": activity_duplicates,
            "resource_coverage_pct": sum(bool(t.recommended_resources) for t in tasks if t.task_type == "learning") / max(1, sum(t.task_type == "learning" for t in tasks)),
            "task_order_consistent": not violations and not missing_prereqs,
            "baseline": {"method": "descending weighted skill gap, no prerequisite handling",
                         "mandatory_dependency_violations": baseline_violations,
                         "weekly_capacity_violations": baseline_capacity_violations,
                         "scheduling_limitations": ["Baseline ordering ignores mandatory prerequisites; dependent objectives may appear before prerequisites.",
                                                     "Weekly capacity is packed greedily and is not optimized."],
                         "skills_ordered": baseline},
            "progress_preserved": bool(roadmap.progress_summary.get("preserved_completed_task_ids", [])) or not roadmap.revisions,
            "reproducible": None, "limitations": roadmap.weekly_schedule.get("limitations", [])}
