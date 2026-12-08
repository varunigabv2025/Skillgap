"""Generate actual illustrative roadmap, schedule, progress, and evaluation reports."""
from __future__ import annotations

import argparse
import csv
import json
import copy
from pathlib import Path

from .evaluate_roadmap import evaluate_roadmap
from .generate_dataset import generate_career_requirements, generate_learning_resources, generate_project_recommendations
from .prerequisite_graph import DEFAULT_PREREQUISITES_PATH, load_prerequisite_graph, serialize_graph
from .progress_tracker import record_activity_completion, reassess_skill
from .adaptive_roadmap import revise_roadmap
from .roadmap import generate_roadmap
from .roadmap_visualization import generate_roadmap_visualizations
from .skill_gap import analyze_skill_gaps

ROOT = Path(__file__).resolve().parents[2]
DEFAULT_REPORT_DIR = ROOT / "reports/roadmap"
EXAMPLE_CAREERS = [
    ("beginner_profile", "Machine Learning Engineer"),
    ("beginner_profile", "Backend Developer"),
    ("data_science_oriented", "Data Scientist"),
    ("data_engineering_oriented", "Data Engineer"),
    ("mixed_interests", "Machine Learning Engineer"),
    ("partially_assessed", "Machine Learning Engineer"),
    ("unmet_prerequisites", "Machine Learning Engineer"),
    ("all_requirements_met", "Data Scientist"),
]


def generate_roadmap_reports(profiles_path=ROOT / "examples/student_profiles.json", *, report_dir=DEFAULT_REPORT_DIR,
                             graph_path=DEFAULT_PREREQUISITES_PATH, requirements=None, resources=None, projects=None):
    report_dir = Path(report_dir)
    report_dir.mkdir(parents=True, exist_ok=True)
    graph = load_prerequisite_graph(graph_path)
    requirements = generate_career_requirements() if requirements is None else requirements
    resources = generate_learning_resources() if resources is None else resources
    projects = generate_project_recommendations() if projects is None else projects
    profiles = json.loads(Path(profiles_path).read_text(encoding="utf-8"))["profiles"]
    profile_map = {item["profile_id"]: {k: v for k, v in item.items() if k != "profile_id"} for item in profiles}
    # Reuse every supplied example profile; two scenarios select variants by target career.
    profile_map["unmet_prerequisites"] = dict(profile_map["ml_oriented"])
    profile_map["unmet_prerequisites"].update({"python": 35, "machine_learning": 20, "deep_learning": 10})
    profile_map["all_requirements_met"] = dict(profile_map["similar_ml_ds"])
    capacities = [4, 8, 10, 12, 6, 5, 3, 7]
    roadmaps, evaluations, scenarios = [], [], []
    for index, (profile_id, career) in enumerate(EXAMPLE_CAREERS):
        profile = profile_map[profile_id]
        roadmap = generate_roadmap(profile, career, graph=graph, requirements=requirements, resources=resources, projects=projects,
                                   weekly_hours=capacities[index], student_id=profile_id)
        gap = analyze_skill_gaps(profile, career, requirements)
        if profile_id == "all_requirements_met" and (gap.identified_skill_gaps or gap.unassessed_skills):
            raise ValueError("all-requirements-met example profile no longer meets the selected career requirements")
        metric = evaluate_roadmap(roadmap, graph, gap)
        repeated = generate_roadmap(profile, career, graph=graph, requirements=requirements, resources=resources,
                                    projects=projects, weekly_hours=capacities[index], student_id=profile_id)
        metric["reproducible"] = roadmap.to_dict() == repeated.to_dict()
        scenarios.append({"profile_id": profile_id, "career": career, "weekly_hours": capacities[index],
                          "roadmap": roadmap.to_dict(), "evaluation": metric})
        roadmaps.append(roadmap)
        evaluations.append(metric)
    (report_dir / "example_roadmaps.json").write_text(json.dumps(scenarios, indent=2, allow_nan=False) + "\n", encoding="utf-8")
    (report_dir / "weekly_schedules.json").write_text(json.dumps([{"profile_id": row["profile_id"], "career": row["career"], **row["roadmap"]["weekly_schedule"]} for row in scenarios], indent=2, allow_nan=False) + "\n", encoding="utf-8")
    rows = []
    for scenario in scenarios:
        for milestone in scenario["roadmap"]["milestones"]:
            rows.append({"profile_id": scenario["profile_id"], "career": scenario["career"], **milestone})
    with (report_dir / "milestone_summary.csv").open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(rows[0]) if rows else ["profile_id", "career"])
        writer.writeheader(); writer.writerows(rows)

    before = copy.deepcopy(roadmaps[0])
    before_profile_score = profile_map["beginner_profile"]["python"]
    first_resource = next((item for task in before.tasks for item in task.recommended_resources), None)
    if first_resource:
        record_activity_completion(before, first_resource["recommendation_id"], activity_type="resource",
                                   learning_hours=float(first_resource.get("estimated_hours") or 0))
    activity_score_unchanged = before_profile_score == profile_map["beginner_profile"]["python"]
    after_profile = dict(profile_map["beginner_profile"])
    after_profile["python"] = 85.0  # explicitly simulated reassessment input
    reassess_skill(before, "python", 85.0)
    after = revise_roadmap(before, after_profile, before.target_career, reason="simulated Python reassessment to 85/100",
        graph=graph, weekly_hours=4, requirements=requirements, resources=resources, projects=projects)
    progress_example = {"activity_completion_does_not_change_proficiency": activity_score_unchanged, "before": before.to_dict(),
                        "after_reassessment": after.to_dict(), "simulated_assessment": {"skill": "python", "score": 85.0}}
    (report_dir / "progress_examples.json").write_text(json.dumps(progress_example, indent=2, allow_nan=False) + "\n", encoding="utf-8")
    comparison = {"reason": after.revisions[-1]["reason"], "added_task_ids": after.revisions[-1]["added_task_ids"],
                  "removed_task_ids": after.revisions[-1]["removed_task_ids"], "reordered_task_ids": after.revisions[-1]["reordered_task_ids"],
                  "preserved_completed_task_ids": after.progress_summary.get("preserved_completed_task_ids", []),
                  "before_task_count": len(before.tasks), "after_task_count": len(after.tasks)}
    (report_dir / "adaptive_roadmap_comparison.json").write_text(json.dumps(comparison, indent=2) + "\n", encoding="utf-8")
    (report_dir / "roadmap_evaluation.json").write_text(json.dumps({"summary": {"roadmaps_evaluated": len(scenarios),
        "mandatory_dependency_violations": sum(item["mandatory_dependency_violations"] for item in evaluations),
        "weekly_capacity_violations": sum(item["weekly_capacity_violations"] for item in evaluations),
        "baseline_mandatory_dependency_violations": sum(item["baseline"]["mandatory_dependency_violations"] for item in evaluations)},
        "per_roadmap": [{"profile_id": scenario["profile_id"], "career": scenario["career"], **scenario["evaluation"]} for scenario in scenarios]}, indent=2, allow_nan=False) + "\n", encoding="utf-8")
    graph_data = serialize_graph(graph)
    summary = ["# Phase 7 Roadmap Summary", "", f"Roadmaps evaluated: {len(scenarios)}", f"Prerequisite graph: {len(graph_data['nodes'])} skills, {len(graph_data['edges'])} dependencies ({sum(e['type']=='mandatory' for e in graph_data['edges'])} mandatory, {sum(e['type']=='recommended' for e in graph_data['edges'])} recommended).",
               f"Planner mandatory dependency violations: {sum(item['mandatory_dependency_violations'] for item in evaluations)}", f"Descending-gap baseline violations: {sum(item['baseline']['mandatory_dependency_violations'] for item in evaluations)}", "", "| Profile | Career | Tasks | Weekly hours | Estimated weeks |", "|---|---|---:|---:|---:|"]
    for scenario in scenarios:
        summary.append(f"| {scenario['profile_id']} | {scenario['career']} | {len(scenario['roadmap']['tasks'])} | {scenario['weekly_hours']} | {scenario['roadmap']['weekly_schedule']['estimated_completion_weeks']} |")
    summary += ["", "These results use illustrative synthetic profiles, manually authored thresholds, and heuristic hours. They do not establish educational effectiveness or guarantee completion dates."]
    (report_dir / "roadmap_summary.md").write_text("\n".join(summary) + "\n", encoding="utf-8")
    generate_roadmap_visualizations(after, graph, report_dir, previous=before)
    return {"scenarios": scenarios, "evaluations": evaluations, "adaptive": comparison, "graph": graph_data}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--profiles", type=Path, default=ROOT / "examples/student_profiles.json")
    parser.add_argument("--report-dir", type=Path, default=DEFAULT_REPORT_DIR)
    parser.add_argument("--graph", type=Path, default=DEFAULT_PREREQUISITES_PATH)
    parser.add_argument("--github-summary", type=Path)
    args = parser.parse_args(argv)
    result = generate_roadmap_reports(args.profiles, report_dir=args.report_dir, graph_path=args.graph)
    print(json.dumps({"roadmaps": len(result["scenarios"]), "graph_nodes": len(result["graph"]["nodes"]),
                      "graph_edges": len(result["graph"]["edges"]), "mandatory_dependency_violations": sum(x["mandatory_dependency_violations"] for x in result["evaluations"]),
                      "report_dir": str(args.report_dir)}, indent=2))
    if args.github_summary:
        with args.github_summary.open("a", encoding="utf-8") as handle:
            handle.write((args.report_dir / "roadmap_summary.md").read_text(encoding="utf-8"))
            handle.write("\n## Evaluation checks\n\n")
            handle.write(f"- Mandatory dependency violations: {sum(x['mandatory_dependency_violations'] for x in result['evaluations'])}\n")
            handle.write(f"- Weekly capacity violations: {sum(x['weekly_capacity_violations'] for x in result['evaluations'])}\n")
            handle.write(f"- Descending-gap baseline dependency violations: {sum(x['baseline']['mandatory_dependency_violations'] for x in result['evaluations'])}\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
