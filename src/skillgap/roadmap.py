"""Prerequisite-aware, rule-based personalized learning roadmap planner."""
from __future__ import annotations

import hashlib
from typing import Any

from .analysis_schema import validate_skill_profile
from .data_validation import SKILLS
from .generate_dataset import generate_career_requirements, generate_learning_resources, generate_project_recommendations
from .graph_algorithms import priority_topological_sort
from .milestones import generate_milestones
from .prerequisite_graph import MANDATORY, transitive_prerequisites
from .recommendation import recommend_for_career
from .roadmap_activities import activities_for_skill
from .roadmap_explanations import explain_assessment, explain_blocked, explain_prerequisite, explain_skill_inclusion
from .roadmap_schema import LearningRoadmap, LearningTask
from .roadmap_scheduler import schedule_tasks
from .skill_gap import analyze_skill_gaps


def _task_id(kind: str, skill: str) -> str:
    return f"{kind}_{hashlib.sha1(skill.encode('utf-8')).hexdigest()[:10]}"


def generate_roadmap(profile: dict[str, Any], career: str, *, graph, weekly_hours: float = 6.0,
                     requirements=None, resources=None, projects=None, recommendations=None,
                     gap_analysis=None, target_date=None, student_id: str | None = None, completed_activities: list[str] | None = None,
                     preferences=None, previous_tasks: list[dict] | None = None) -> LearningRoadmap:
    """Create deterministic assessment and learning objectives without inferring mastery."""
    from .prerequisite_graph import validate_prerequisite_graph
    validate_prerequisite_graph(graph)
    scores = validate_skill_profile(profile)
    requirements = generate_career_requirements() if requirements is None else requirements
    resources = generate_learning_resources() if resources is None else resources
    projects = generate_project_recommendations() if projects is None else projects
    analysis = gap_analysis or analyze_skill_gaps(scores, career, requirements)
    if analysis.target_career != career:
        raise ValueError("Phase 5 gap analysis target career does not match selected roadmap career")
    if recommendations is None:
        recommendations = recommend_for_career(scores, career, requirements=requirements, resources=resources,
                                               projects=projects, top_k=100, preferences=preferences,
                                               project_difficulty=getattr(preferences, "difficulty", None),
                                               available_project_hours=getattr(preferences, "available_hours", None),
                                               preferred_skills=tuple(getattr(preferences, "preferred_skills", ())))
        recommendations = recommendations.to_dict()
    elif hasattr(recommendations, "to_dict"):
        recommendations = recommendations.to_dict()
    if not isinstance(recommendations, dict):
        raise ValueError("Phase 6 recommendations must be a recommendation response or JSON-compatible dictionary")
    prev = {task["task_id"]: task for task in (previous_tasks or [])}
    excluded = set(completed_activities or [])
    needed: dict[str, float] = {}
    reasons: dict[str, str] = {}
    for item in analysis.skill_analysis:
        if item.importance_weight is None:
            continue
        if item.current_proficiency is None:
            needed[item.skill] = float(item.required_proficiency or 0)
            reasons[item.skill] = "it is an applicable career skill without an assessment"
        elif (item.absolute_gap or 0) > 0:
            needed[item.skill] = float(item.required_proficiency or 0)
            reasons[item.skill] = "its assessed proficiency is below the selected career requirement"
    # Expand mandatory requirements iteratively so each edge's threshold is honored.
    queue = list(needed)
    visited = set()
    while queue:
        dependent = queue.pop(0)
        if dependent in visited:
            continue
        visited.add(dependent)
        for prerequisite in graph.predecessors(dependent):
            edge = graph.edges[prerequisite, dependent]
            if edge["type"] != MANDATORY:
                continue
            threshold = float(edge["minimum_proficiency"])
            if scores[prerequisite] is None or scores[prerequisite] < threshold:
                if prerequisite not in needed or needed[prerequisite] < threshold:
                    needed[prerequisite] = max(needed.get(prerequisite, 0), threshold)
                    queue.append(prerequisite)
                reasons.setdefault(prerequisite, f"it is a mandatory prerequisite needed to unlock {dependent}")
    priorities = {item.skill: float(item.priority_score or 0) for item in analysis.skill_analysis}
    # A prerequisite inherits priority from its dependent objective when it has no career gap score.
    for skill in needed:
        downstream = [item for item in needed if skill in transitive_prerequisites(graph, item, mandatory_only=True)]
        if skill not in priorities or priorities[skill] == 0:
            priorities[skill] = max((priorities.get(item, 1.0) for item in downstream), default=1.0)

    ordered_skills = priority_topological_sort(graph, priorities, lambda attr: attr["type"] == MANDATORY)
    ordered_skills = [skill for skill in ordered_skills if skill in needed]
    tasks: list[LearningTask] = []
    assessment_ids: dict[str, str] = {}
    learning_ids: dict[str, str] = {}
    for skill in ordered_skills:
        if scores[skill] is None:
            assessment_id = _task_id("assessment", skill)
            assessment_ids[skill] = assessment_id
            task = LearningTask(assessment_id, f"Assess {skill.replace('_', ' ')}", "assessment", skill, None,
                                needed[skill], 0.5, priorities.get(skill, 0), [], [], [],
                                ["Record a current skill assessment with evidence."], "assessment_required", explain_assessment(skill))
            task_dict = prev.get(assessment_id)
            if task_dict and task_dict.get("status") == "completed":
                task.status = "completed"
            tasks.append(task)
        # Estimated hours are an explicit educational heuristic; no trained duration model is used.
        current = scores[skill] or 0.0
        gap = max(needed[skill] - current, 0.0)
        hours = max(2.0, min(20.0, round(gap / 5.0, 1)))
        learning_ids[skill] = _task_id("learn", skill)
    # Recommendations are content-based and reused from Phase 6.
    activity_index = {}
    assigned = set(excluded)
    for skill in ordered_skills:
        activity_index[skill] = activities_for_skill(recommendations, skill, excluded_ids=assigned)
        assigned.update(item.get("recommendation_id") for key in ("resources", "projects") for item in activity_index[skill][key])
    for skill in ordered_skills:
        prereq_ids = []
        if skill in assessment_ids:
            prereq_ids.append(assessment_ids[skill])
        for prerequisite in graph.predecessors(skill):
            edge = graph.edges[prerequisite, skill]
            if edge["type"] != MANDATORY or prerequisite not in needed:
                continue
            if prerequisite in assessment_ids:
                prereq_ids.append(assessment_ids[prerequisite])
            if prerequisite in learning_ids:
                prereq_ids.append(learning_ids[prerequisite])
        grouped = activity_index[skill]
        learning_status = "blocked" if prereq_ids else "available"
        prior = prev.get(learning_ids[skill])
        if prior and prior.get("status") == "completed" and scores[skill] is not None and scores[skill] >= needed[skill]:
            learning_status = "completed"
        elif prior and prior.get("status") in {"in_progress", "reassessment_required"}:
            learning_status = prior["status"]
        explanation = explain_skill_inclusion(skill, reasons.get(skill, "it is needed for the selected career objective"))
        for prerequisite in graph.predecessors(skill):
            dependency = graph.edges[prerequisite, skill]
            if dependency["type"] == MANDATORY and prerequisite in needed:
                explanation += " " + explain_prerequisite(prerequisite, skill, dependency["minimum_proficiency"])
        if prereq_ids:
            explanation += " " + explain_blocked(task_title=f"Develop {skill.replace('_', ' ')}", prerequisites=sorted(set(prereq_ids)))
        if grouped["coverage_limitation"]:
            explanation += " " + grouped["coverage_limitation"]
        task = LearningTask(learning_ids[skill], f"Develop {skill.replace('_', ' ')}", "learning", skill,
                            scores[skill], needed[skill], max(2.0, min(20.0, round(max(needed[skill] - (scores[skill] or 0), 0) / 5.0, 1))),
                            priorities.get(skill, 0), sorted(set(prereq_ids)), grouped["resources"], grouped["projects"],
                            [f"Complete selected learning activities and record an updated {skill} assessment of at least {needed[skill]:g}.",
                             "Activity completion alone does not verify proficiency."], learning_status, explanation)
        tasks.append(task)
    # Stable global order keeps prerequisite tasks ahead of dependents; assessment before its own learning task.
    task_rank = {skill: index for index, skill in enumerate(ordered_skills)}
    tasks.sort(key=lambda task: (task_rank[task.skill], 0 if task.task_type == "assessment" else 1, task.task_id))
    task_dicts = [item.to_dict() for item in tasks]
    schedule = schedule_tasks(task_dicts, weekly_hours, target_date=target_date)
    schedule["profile_assessed_skill_count"] = sum(score is not None for score in scores.values())
    milestones = generate_milestones(task_dicts, career)
    limitations = list(analysis.limitations) + ["Roadmap rules and proficiency thresholds are illustrative educational assumptions.",
                 "Completing resources or projects does not automatically increase verified skill proficiency.",
                 "No activity is assigned when the supplied catalog lacks relevant content."]
    roadmap = LearningRoadmap("roadmap_" + hashlib.sha1(f"{student_id}|{career}".encode()).hexdigest()[:12],
                              student_id, career, tasks, milestones, schedule,
                              {"completion_pct": 0.0, "completed_tasks": sum(t.status == "completed" for t in tasks),
                               "total_tasks": len(tasks), "remaining_learning_hours": sum(t.estimated_learning_hours or 0 for t in tasks if t.status != "completed"),
                               "available_next_tasks": [t.task_id for t in tasks if t.status in {"available", "assessment_required"}],
                               "blocked_tasks": [t.task_id for t in tasks if t.status == "blocked"]}, [], limitations,
                              skill_assessments=scores)
    return roadmap
