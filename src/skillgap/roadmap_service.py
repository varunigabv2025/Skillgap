"""Reusable orchestration service for roadmap, progress, and export workflows."""
from __future__ import annotations

import json
from pathlib import Path

from .adaptive_roadmap import revise_roadmap
from .prerequisite_graph import DEFAULT_PREREQUISITES_PATH, load_prerequisite_graph
from .progress_tracker import (load_progress, record_activity_completion, reassess_skill,
                               save_progress, update_task_status)
from .roadmap import generate_roadmap


def create_roadmap(profile, career, *, graph=None, **kwargs):
    return generate_roadmap(profile, career, graph=graph or load_prerequisite_graph(), **kwargs)


def available_next_tasks(roadmap):
    return [task.to_dict() for task in roadmap.tasks if task.status in {"available", "assessment_required"}]


def blocked_tasks(roadmap):
    return [task.to_dict() for task in roadmap.tasks if task.status == "blocked"]


def update_progress(roadmap, task_id, status, *, skill_scores=None):
    return update_task_status(roadmap, task_id, status, skill_scores=skill_scores)


def update_assessment(roadmap, skill, score):
    return reassess_skill(roadmap, skill, score)


def revise_learning_roadmap(roadmap, profile, career, *, reason, graph=None, **kwargs):
    return revise_roadmap(roadmap, profile, career, reason=reason, graph=graph or load_prerequisite_graph(), **kwargs)


def export_roadmap(roadmap, path: str | Path) -> Path:
    destination = Path(path)
    destination.parent.mkdir(parents=True, exist_ok=True)
    destination.write_text(json.dumps(roadmap.to_dict(), indent=2, allow_nan=False) + "\n", encoding="utf-8")
    return destination


def main(argv=None) -> int:
    import argparse
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--profile-json", type=Path, required=True)
    parser.add_argument("--profile-id")
    parser.add_argument("--career", required=True)
    parser.add_argument("--weekly-hours", type=float, default=6)
    parser.add_argument("--target-date")
    parser.add_argument("--graph", type=Path, default=DEFAULT_PREREQUISITES_PATH)
    parser.add_argument("--output", type=Path, default=Path("reports/roadmap/roadmap.json"))
    parser.add_argument("--previous-roadmap", type=Path)
    parser.add_argument("--revision-reason")
    parser.add_argument("--task-id")
    parser.add_argument("--status", choices=("in_progress", "completed"))
    parser.add_argument("--complete-activity")
    parser.add_argument("--activity-type", choices=("resource", "project"))
    parser.add_argument("--learning-hours", type=float, default=0.0)
    parser.add_argument("--reassess-skill")
    parser.add_argument("--score", type=float)
    parser.add_argument("--difficulty", choices=("beginner", "intermediate", "advanced"))
    parser.add_argument("--preferred-skills", nargs="*", default=[])
    args = parser.parse_args(argv)
    payload = json.loads(args.profile_json.read_text(encoding="utf-8"))
    if "profiles" in payload:
        options = payload["profiles"]
        if args.profile_id:
            match = next((item for item in options if item.get("profile_id") == args.profile_id), None)
            if match is None:
                parser.error(f"profile id not found: {args.profile_id}")
            payload = match
        else:
            payload = options[0]
    student_id = payload.pop("profile_id", None)
    graph = load_prerequisite_graph(args.graph)
    from .resource_recommender import ResourcePreferences
    preferences = ResourcePreferences(difficulty=args.difficulty, preferred_skills=tuple(args.preferred_skills))
    if args.previous_roadmap:
        roadmap = load_progress(args.previous_roadmap)
    else:
        roadmap = create_roadmap(payload, args.career, graph=graph, weekly_hours=args.weekly_hours,
                                 target_date=args.target_date, student_id=student_id, preferences=preferences)
    if args.complete_activity:
        if not args.activity_type:
            parser.error("--activity-type is required with --complete-activity")
        record_activity_completion(roadmap, args.complete_activity, activity_type=args.activity_type, learning_hours=args.learning_hours)
    if args.reassess_skill:
        if args.score is None:
            parser.error("--score is required with --reassess-skill")
        reassess_skill(roadmap, args.reassess_skill, args.score)
        payload[args.reassess_skill] = args.score
    if args.task_id:
        if not args.status:
            parser.error("--status is required with --task-id")
        update_task_status(roadmap, args.task_id, args.status,
                           skill_scores=roadmap.progress_summary.get("verified_skill_scores", payload))
    elif args.status:
        parser.error("--task-id is required with --status")
    if args.previous_roadmap:
        changed = bool(args.complete_activity or args.reassess_skill or args.task_id)
        if not changed and not args.revision_reason:
            parser.error("--revision-reason is required to recalculate an existing roadmap")
        if changed:
            payload.update(roadmap.progress_summary.get("verified_skill_scores", {}))
            reason = args.revision_reason or (f"updated assessment: {args.reassess_skill}" if args.reassess_skill
                       else f"completed learning activity: {args.complete_activity}" if args.complete_activity
                       else f"task progress update: {args.task_id} -> {args.status}")
            roadmap = revise_learning_roadmap(roadmap, payload, args.career, reason=reason,
                graph=graph, weekly_hours=args.weekly_hours, target_date=args.target_date, student_id=student_id, preferences=preferences)
        else:
            roadmap = revise_learning_roadmap(roadmap, payload, args.career, reason=args.revision_reason,
                graph=graph, weekly_hours=args.weekly_hours, target_date=args.target_date, student_id=student_id, preferences=preferences)
    export_roadmap(roadmap, args.output)
    print(json.dumps({"output": str(args.output), "task_count": len(roadmap.tasks),
                      "available_next_tasks": [t["task_id"] for t in available_next_tasks(roadmap)],
                      "estimated_completion_weeks": roadmap.weekly_schedule["estimated_completion_weeks"]}, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
