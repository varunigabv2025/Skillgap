"""Evaluate recommendation rankings against explicit manual skill relevance cases."""

from __future__ import annotations

import argparse
import json
import math
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

from .career_requirements import DEFAULT_REQUIREMENTS_PATH, load_career_requirements
from .data_validation import CAREERS, SKILLS
from .project_loader import load_projects
from .project_recommender import recommend_projects
from .recommendation import _load_profile
from .resource_loader import load_resources
from .resource_recommender import ResourcePreferences, recommend_resources
from .skill_gap import analyze_skill_gaps

ROOT = Path(__file__).resolve().parents[2]
DEFAULT_JUDGMENTS = ROOT / "examples/recommendation_relevance.json"
DEFAULT_PROFILES = ROOT / "examples/student_profiles.json"


def ranking_metrics(recommendations: list[dict[str, Any]], relevant_skills: set[str], k: int,
                    candidate_count: int | None = None, gap_skills: set[str] | None = None,
                    relevant_candidate_count: int | None = None) -> dict[str, float]:
    if isinstance(k, bool) or not isinstance(k, int) or k <= 0:
        raise ValueError("k must be a positive integer")
    selected = recommendations[:k]
    recommended_skills = [set(item.get("relevant_skills", item.get("practice_skills", []))) for item in selected]
    relevant_hits = [bool(skills & relevant_skills) for skills in recommended_skills]
    relevant_count = sum(relevant_hits)
    # Precision@K uses K as its denominator even when fewer than K items exist.
    precision = relevant_count / k
    if relevant_candidate_count is not None and (isinstance(relevant_candidate_count, bool) or not isinstance(relevant_candidate_count, int) or relevant_candidate_count < 0):
        raise ValueError("relevant_candidate_count must be a non-negative integer")
    judged_items = max(len(relevant_skills), relevant_count) if relevant_candidate_count is None else relevant_candidate_count
    recall = relevant_count / judged_items if judged_items else 0.0
    f1 = (2 * precision * recall / (precision + recall)) if precision + recall else 0.0
    reciprocal_rank = 0.0
    for rank, hit in enumerate(relevant_hits, 1):
        if hit:
            reciprocal_rank = 1.0 / rank
            break
    dcg = sum((1.0 / math.log2(rank + 1)) for rank, hit in enumerate(relevant_hits, 1) if hit)
    ideal_count = min(k, judged_items)
    ideal_dcg = sum(1.0 / math.log2(rank + 1) for rank in range(1, ideal_count + 1))
    ndcg = dcg / ideal_dcg if ideal_dcg else 0.0
    item_coverage = len({item.get("recommendation_id") for item in selected if item.get("recommendation_id")}) / candidate_count if candidate_count else 0.0
    all_skills = set().union(*recommended_skills) if recommended_skills else set()
    gap_set = gap_skills if gap_skills is not None else relevant_skills
    gap_coverage = len(all_skills & gap_set) / len(gap_set) if gap_set else 0.0
    assignments = sum(len(skills) for skills in recommended_skills)
    diversity = len(all_skills) / assignments if assignments else 0.0
    return {"precision_at_k": precision, "recall_at_k": recall, "f1_at_k": f1,
            "mrr": reciprocal_rank, "ndcg_at_k": ndcg, "recommendation_coverage": item_coverage,
            "skill_gap_coverage": gap_coverage, "recommendation_diversity": diversity}


def _baseline_resources(catalog: pd.DataFrame, gap_skills: set[str], k: int) -> list[dict[str, Any]]:
    rows = catalog.loc[catalog["skill"].isin(gap_skills)].sort_values("resource_id", kind="stable").head(k)
    return [{"recommendation_id": row.resource_id, "relevant_skills": [row.skill]} for row in rows.itertuples(index=False)]


def _baseline_projects(catalog: pd.DataFrame, career: str, gap_skills: set[str], k: int) -> list[dict[str, Any]]:
    selected = []
    for row in catalog.itertuples(index=False):
        row_skills = {item.strip() for item in row.skills.split(";")}
        careers = {item.strip() for item in row.relevant_careers.split(";")}
        if career in careers and row_skills & gap_skills:
            selected.append({"recommendation_id": row.project_id, "practice_skills": sorted(row_skills & gap_skills)})
    return sorted(selected, key=lambda item: item["recommendation_id"])[:k]


def run_recommendation_evaluation(
    *, profiles_path: str | Path = DEFAULT_PROFILES, judgments_path: str | Path = DEFAULT_JUDGMENTS,
    requirements_path: str | Path = DEFAULT_REQUIREMENTS_PATH, resources_path: str | Path = ROOT / "data/raw/resources.csv",
    projects_path: str | Path = ROOT / "data/raw/projects.csv", report_dir: str | Path = ROOT / "reports/recommendations",
    top_k: int = 5, visualize: bool = True, github_summary_path: str | Path | None = None,
) -> dict[str, Any]:
    profiles = {str(item.get("profile_id", f"profile_{index+1}")): item for index, item in enumerate(_load_profile(Path(profiles_path)))}
    judgments_payload = json.loads(Path(judgments_path).read_text(encoding="utf-8"))
    cases = judgments_payload.get("cases")
    if not isinstance(cases, list):
        raise ValueError("judgments file must contain a cases list")
    requirements = load_career_requirements(requirements_path)
    resources = load_resources(resources_path)
    projects = load_projects(projects_path)
    report_path = Path(report_dir); report_path.mkdir(parents=True, exist_ok=True)
    resource_batches, project_batches, comparison_rows, eval_cases = [], [], [], []
    all_results: list[dict[str, Any]] = []
    for profile in profiles.values():
        cleaned = {key: value for key, value in profile.items() if key != "profile_id"}
        for career in CAREERS:
            analysis = analyze_skill_gaps(cleaned, career, requirements)
            resources_out = recommend_resources(cleaned, analysis, resources,
                preferences=ResourcePreferences(max_recommendations=top_k), requirements=requirements)
            projects_out = recommend_projects(cleaned, analysis, projects, top_k=top_k, requirements=requirements)
            gap_set = set(analysis.identified_skill_gaps)
            baseline_resources = _baseline_resources(resources, gap_set, top_k)
            baseline_projects = _baseline_projects(projects, career, gap_set, top_k)
            entry = {"profile_id": profile.get("profile_id"), "target_career": career,
                     "assessment_completeness_pct": analysis.assessment_completeness.completeness_pct,
                     "resource_recommendations": resources_out, "project_recommendations": projects_out,
                     "limitations": list(analysis.limitations)}
            all_results.append(entry)
            resource_batches.append({"profile_id": profile.get("profile_id"), "target_career": career, "recommendations": resources_out})
            project_batches.append({"profile_id": profile.get("profile_id"), "target_career": career, "recommendations": projects_out})
            comparison_rows.append({"profile_id": profile.get("profile_id"), "career": career,
                "assessment_completeness_pct": analysis.assessment_completeness.completeness_pct,
                "resource_recommendation_ids": ";".join(item["recommendation_id"] for item in resources_out),
                "project_recommendation_ids": ";".join(item["recommendation_id"] for item in projects_out),
                "baseline_resource_ids": ";".join(item["recommendation_id"] for item in baseline_resources),
                "baseline_project_ids": ";".join(item["recommendation_id"] for item in baseline_projects),
                "resource_readiness": ";".join(item["prerequisite_readiness"] for item in resources_out),
                "project_readiness": ";".join(item["prerequisite_readiness"] for item in projects_out)})
    for case in cases:
        profile_id, career = case["profile_id"], case["career"]
        if profile_id not in profiles or career not in CAREERS:
            raise ValueError(f"invalid relevance judgment profile/career: {profile_id}/{career}")
        judged = set(case.get("relevant_skills", []))
        unknown_judgments = sorted(judged - set(SKILLS))
        if unknown_judgments:
            raise ValueError(f"unknown manually judged skill(s): {', '.join(unknown_judgments)}")
        profile = {key: value for key, value in profiles[profile_id].items() if key != "profile_id"}
        analysis = analyze_skill_gaps(profile, career, requirements)
        gap_skills = set(analysis.identified_skill_gaps)
        base_res = _baseline_resources(resources, gap_skills, top_k)
        base_proj = _baseline_projects(projects, career, gap_skills, top_k)
        personal_res = recommend_resources(profile, analysis, resources,
            preferences=ResourcePreferences(max_recommendations=top_k), requirements=requirements)
        personal_proj = recommend_projects(profile, analysis, projects, top_k=top_k, requirements=requirements)
        relevant_resource_candidates = int(resources.loc[resources["skill"].isin(gap_skills) & resources["skill"].isin(judged)].shape[0])
        relevant_project_candidates = 0
        for row in projects.itertuples(index=False):
            row_skills = {item.strip() for item in row.skills.split(";")}
            careers = {item.strip() for item in row.relevant_careers.split(";")}
            if career in careers and row_skills & gap_skills and row_skills & judged:
                relevant_project_candidates += 1
        eval_cases.append({"profile_id": profile_id, "career": career, "relevant_skills": sorted(judged),
            "gap_skills": sorted(gap_skills), "resource": {
                "personalized": ranking_metrics(personal_res, judged, top_k, len(resources), gap_skills, relevant_resource_candidates),
                "baseline": ranking_metrics(base_res, judged, top_k, len(resources), gap_skills, relevant_resource_candidates)},
            "project": {
                "personalized": ranking_metrics(personal_proj, judged, top_k, len(projects), gap_skills, relevant_project_candidates),
                "baseline": ranking_metrics(base_proj, judged, top_k, len(projects), gap_skills, relevant_project_candidates)}})
    metric_names = ("precision_at_k", "recall_at_k", "f1_at_k", "mrr", "ndcg_at_k", "recommendation_coverage", "skill_gap_coverage", "recommendation_diversity")
    overall = {}
    for kind in ("resource", "project"):
        overall[kind] = {}
        for strategy in ("personalized", "baseline"):
            overall[kind][strategy] = {metric: float(np.mean([case[kind][strategy][metric] for case in eval_cases])) if eval_cases else 0.0 for metric in metric_names}
    metrics = {"top_k": top_k, "cases": eval_cases, "overall": overall,
        "evaluation_method": "Macro average over manually authored profile/career skill-level judgments; binary relevance when a recommended item covers at least one judged skill.",
        "limitations": [judgments_payload.get("limitations", "Judgments are manual and illustrative."),
                        "These scores do not measure real student satisfaction, learning outcomes, or career success."]}
    (report_path / "resource_recommendations.json").write_text(json.dumps({"recommendations": resource_batches, "synthetic_profiles": True}, indent=2, allow_nan=False) + "\n", encoding="utf-8")
    (report_path / "project_recommendations.json").write_text(json.dumps({"recommendations": project_batches, "synthetic_profiles": True}, indent=2, allow_nan=False) + "\n", encoding="utf-8")
    (report_path / "recommendation_metrics.json").write_text(json.dumps(metrics, indent=2, allow_nan=False) + "\n", encoding="utf-8")
    pd.DataFrame(comparison_rows).to_csv(report_path / "recommendation_comparison.csv", index=False)
    lines = ["# Content-based recommendation example results", "", "Actual generated rankings over the eight illustrative profiles and four careers.", "",
        "| Profile | Career | Resource recommendations | Project recommendations |", "|---|---|---|---|"]
    for row in all_results:
        lines.append(f"| {row['profile_id']} | {row['target_career']} | {', '.join(x['title'] for x in row['resource_recommendations']) or 'None eligible'} | {', '.join(x['title'] for x in row['project_recommendations']) or 'None eligible'} |")
    lines += ["", "## Macro evaluation metrics", "", "Manually authored relevance judgments; not real-world evidence.", "",
        "| Candidate type | Strategy | Precision@K | Recall@K | F1@K | MRR | NDCG@K |", "|---|---|---:|---:|---:|---:|---:|"]
    for kind in ("resource", "project"):
        for strategy in ("personalized", "baseline"):
            metric = overall[kind][strategy]
            lines.append(f"| {kind} | {strategy} | {metric['precision_at_k']:.3f} | {metric['recall_at_k']:.3f} | {metric['f1_at_k']:.3f} | {metric['mrr']:.3f} | {metric['ndcg_at_k']:.3f} |")
    (report_path / "recommendation_summary.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    if visualize:
        from .recommendation_visualization import generate_recommendation_visualizations
        generate_recommendation_visualizations(resource_batches, project_batches, metrics, report_path)
    summary_path = github_summary_path or None
    if summary_path:
        with Path(summary_path).open("a", encoding="utf-8") as stream:
            stream.write("\n## Phase 6 recommendation evaluation\n\n")
            stream.write(f"Manual relevance cases: {len(eval_cases)}; top K: {top_k}.\n\n")
            stream.write("| Type | Strategy | Precision@K | Recall@K | F1@K | MRR | NDCG@K |\n|---|---|---:|---:|---:|---:|---:|\n")
            for kind in ("resource", "project"):
                for strategy in ("personalized", "baseline"):
                    metric = overall[kind][strategy]
                    stream.write(f"| {kind} | {strategy} | {metric['precision_at_k']:.3f} | {metric['recall_at_k']:.3f} | {metric['f1_at_k']:.3f} | {metric['mrr']:.3f} | {metric['ndcg_at_k']:.3f} |\n")
            representative = next((row for row in all_results if row["resource_recommendations"] or row["project_recommendations"]), {})
            resource_titles = ", ".join(item["title"] for item in representative.get("resource_recommendations", [])[:3]) or "None eligible"
            project_titles = ", ".join(item["title"] for item in representative.get("project_recommendations", [])[:3]) or "None eligible"
            stream.write(f"\nRepresentative example ({representative.get('profile_id', 'none')}, {representative.get('target_career', 'none')}): resources: {resource_titles}; projects: {project_titles}.\n")
    return {"metrics": metrics, "examples": all_results, "reports": report_path}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--profiles", type=Path, default=DEFAULT_PROFILES)
    parser.add_argument("--judgments", type=Path, default=DEFAULT_JUDGMENTS)
    parser.add_argument("--requirements", type=Path, default=DEFAULT_REQUIREMENTS_PATH)
    parser.add_argument("--resources", type=Path, default=ROOT / "data/raw/resources.csv")
    parser.add_argument("--projects", type=Path, default=ROOT / "data/raw/projects.csv")
    parser.add_argument("--report-dir", type=Path, default=ROOT / "reports/recommendations")
    parser.add_argument("--top-k", type=int, default=5)
    parser.add_argument("--no-visualize", action="store_true")
    parser.add_argument("--github-summary", type=Path)
    args = parser.parse_args(argv)
    try:
        result = run_recommendation_evaluation(profiles_path=args.profiles, judgments_path=args.judgments,
            requirements_path=args.requirements, resources_path=args.resources, projects_path=args.projects,
            report_dir=args.report_dir, top_k=args.top_k, visualize=not args.no_visualize,
            github_summary_path=args.github_summary)
        print(json.dumps(result["metrics"]["overall"], indent=2, allow_nan=False))
        return 0
    except (OSError, ValueError, json.JSONDecodeError) as exc:
        parser.exit(2, f"Recommendation evaluation error: {exc}\n")


if __name__ == "__main__":
    raise SystemExit(main())
