"""Deterministic, rule-based skill gap and weighted career coverage analysis."""

from __future__ import annotations

import argparse
import json
import os
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

from .analysis_schema import (
    AssessmentCompleteness, CareerSkillGapAnalysis, CoverageResult,
    SkillAnalysis, SkillGapValidationError, validate_skill_profile,
)
from .career_requirements import (
    DEFAULT_REQUIREMENTS_PATH, CareerRequirementsError, get_career_requirements,
    list_supported_careers, load_career_requirements, validate_career_name,
)
from .data_validation import CAREERS, SKILLS

ROOT = Path(__file__).resolve().parents[2]
DEFAULT_EXAMPLES = ROOT / "examples/student_profiles.json"
DEFAULT_REPORT_DIR = ROOT / "reports/skill_gap"
NOT_APPLICABLE_TEXT = "No illustrative requirement is defined; this does not imply the skill is irrelevant."
CAREER_LIMITATIONS = (
    "Career requirements are illustrative, manually authored thresholds rather than verified labor-market standards.",
    "Coverage describes only assessed applicable requirements; it is not employment probability, career success, or personal ability.",
    "This deterministic skill gap analysis is separate from the Phase 4 machine-learning profile prediction.",
    "Priority ranking is not prerequisite-aware learning order; prerequisites are outside this phase.",
)


@dataclass(frozen=True)
class PriorityThresholds:
    """Configurable thresholds applied to weighted-gap priority_score points."""

    high_min_score: float = 7.5
    medium_min_score: float = 3.0

    def __post_init__(self) -> None:
        if self.medium_min_score < 0 or self.high_min_score < self.medium_min_score:
            raise ValueError("priority thresholds must satisfy high_min_score >= medium_min_score >= 0")


def _priority_tier(score: float, thresholds: PriorityThresholds) -> str:
    if score >= thresholds.high_min_score:
        return "high_priority"
    if score >= thresholds.medium_min_score:
        return "medium_priority"
    return "low_priority"


def analyze_skill_gaps(
    profile: dict[str, Any], career: str, requirements: pd.DataFrame | str | Path | None = None,
    *, priority_thresholds: PriorityThresholds = PriorityThresholds(),
) -> CareerSkillGapAnalysis:
    """Calculate independent per-skill gaps; absent measurements remain unassessed."""
    normalized = validate_skill_profile(profile)
    selected_career = validate_career_name(career)
    table = load_career_requirements(DEFAULT_REQUIREMENTS_PATH if requirements is None else requirements) if isinstance(requirements, (str, Path)) or requirements is None else requirements
    applicable = get_career_requirements(table, selected_career)
    by_skill = {row.skill: row for row in applicable.itertuples(index=False)}
    applicable_weight = float(applicable["importance_weight"].sum())
    if not np.isfinite(applicable_weight) or applicable_weight <= 0:
        raise CareerRequirementsError(f"career '{selected_career}' has no positive applicable importance weight")
    output: list[SkillAnalysis] = []
    for skill in SKILLS:
        requirement = by_skill.get(skill)
        current = normalized[skill]
        if requirement is None:
            output.append(SkillAnalysis(skill, current, None, None, None, None, None, None, "not_applicable", None, "not_applicable"))
            continue
        required = float(requirement.required_score)
        weight = float(requirement.importance_weight)
        if current is None:
            output.append(SkillAnalysis(skill, None, required, weight, None, None, None, None, "unassessed", None, "assessment_required"))
            continue
        absolute_gap = max(required - current, 0.0)
        if required == 0:
            relative_gap = 0.0
            coverage = 1.0
        else:
            relative_gap = absolute_gap / required
            coverage = min(current / required, 1.0)
        weighted_gap = weight * relative_gap
        priority_score = weighted_gap * 100.0
        if current == 0 and required > 0:
            status = "zero_proficiency_below_requirement"
        elif current > required:
            status = "requirement_exceeded"
        elif current == required:
            status = "requirement_met"
        elif required == 0:
            status = "requirement_met"
        else:
            status = "below_requirement"
        tier = _priority_tier(priority_score, priority_thresholds) if absolute_gap > 0 else "requirements_met"
        output.append(SkillAnalysis(
            skill=skill, current_proficiency=current, required_proficiency=required,
            importance_weight=weight, absolute_gap=absolute_gap, relative_gap=relative_gap,
            weighted_gap=weighted_gap, skill_coverage=coverage, assessment_status=status,
            priority_score=priority_score, priority_tier=tier,
        ))
    requirements_by_name = {item.skill: item for item in output}
    assessed = [item for item in output if item.importance_weight is not None and item.current_proficiency is not None]
    unassessed = [item for item in output if item.importance_weight is not None and item.current_proficiency is None]
    assessed_weight = float(sum(item.importance_weight or 0.0 for item in assessed))
    completeness_pct = 100.0 * assessed_weight / applicable_weight
    completeness = AssessmentCompleteness(
        assessed_weight=assessed_weight, total_applicable_weight=applicable_weight,
        completeness_pct=completeness_pct, assessed_skill_count=len(assessed),
        unassessed_skill_count=len(unassessed), applicable_skill_count=len(applicable),
        is_complete=not unassessed,
    )
    if assessed_weight == 0:
        coverage = CoverageResult(None, "unavailable", 0.0, applicable_weight,
                                  "No applicable skills were assessed; coverage is unavailable.")
    else:
        coverage_pct = 100.0 * sum((item.importance_weight or 0.0) * (item.skill_coverage or 0.0) for item in assessed) / assessed_weight
        status = "complete_assessment" if not unassessed else "partial_assessment"
        interpretation = "Weighted coverage across all applicable requirements." if not unassessed else "Partial-assessment coverage uses assessed applicable weights only; unassessed skills are excluded, not treated as mastered or as zero."
        coverage = CoverageResult(float(coverage_pct), status, assessed_weight, applicable_weight, interpretation)
    gaps = [item.skill for item in assessed if (item.absolute_gap or 0.0) > 0]
    met = [item.skill for item in assessed if item.assessment_status == "requirement_met"]
    exceeded = [item.skill for item in assessed if item.assessment_status == "requirement_exceeded"]
    priority_gaps = sorted(
        (item for item in assessed if (item.absolute_gap or 0.0) > 0),
        key=lambda item: (-(item.priority_score or 0.0), SKILLS.index(item.skill)),
    )
    categories = {
        tier: tuple(item.skill for item in priority_gaps if item.priority_tier == tier)
        for tier in ("high_priority", "medium_priority", "low_priority")
    }
    sources = tuple(dict.fromkeys(str(value) for value in applicable["requirement_source"]))
    limitations = list(CAREER_LIMITATIONS)
    if unassessed:
        limitations.append("Some career-applicable skills are unassessed; current coverage and gap counts may change when assessed.")
    if any(item.assessment_status == "not_applicable" for item in output):
        limitations.append(NOT_APPLICABLE_TEXT)
    return CareerSkillGapAnalysis(
        target_career=selected_career,
        overall_skill_coverage=coverage,
        assessment_completeness=completeness,
        skill_analysis=tuple(output),
        identified_skill_gaps=tuple(gaps),
        requirements_met=tuple(met),
        requirements_exceeded=tuple(exceeded),
        unassessed_skills=tuple(item.skill for item in unassessed),
        priority_ranked_gaps=tuple(priority_gaps), priority_categories=categories,
        total_applicable_skill_count=len(applicable), requirement_source=sources,
        limitations=tuple(limitations),
    )


def _example_profiles(path: Path) -> list[dict[str, Any]]:
    payload = json.loads(path.read_text(encoding="utf-8"))
    profiles = payload.get("profiles") if isinstance(payload, dict) and "profiles" in payload else [payload] if isinstance(payload, dict) else payload
    if not isinstance(profiles, list):
        raise SkillGapValidationError("example input must be a list or an object containing a profiles list")
    return profiles


def run_example_analysis(
    profiles_path: str | Path = DEFAULT_EXAMPLES,
    requirements_path: str | Path = DEFAULT_REQUIREMENTS_PATH,
    report_dir: str | Path = DEFAULT_REPORT_DIR,
    *, generate_visualizations: bool = True,
    github_summary_path: str | Path | None = None,
) -> dict[str, Any]:
    """Analyze all supplied profiles across all careers and write generated reports."""
    from .career_comparison import compare_careers
    from .skill_gap_visualization import generate_skill_gap_visualizations

    profiles_file = Path(profiles_path)
    report_path = Path(report_dir); report_path.mkdir(parents=True, exist_ok=True)
    requirements = load_career_requirements(requirements_path)
    profiles = _example_profiles(profiles_file)
    outputs: list[dict[str, Any]] = []
    csv_rows: list[dict[str, Any]] = []
    comparisons = []
    by_id: dict[str, dict[str, Any]] = {}
    for profile in profiles:
        if not isinstance(profile, dict):
            raise SkillGapValidationError("every example profile must be an object")
        profile_id = profile.get("profile_id", f"profile_{len(outputs) + 1}")
        if not isinstance(profile_id, str) or not profile_id.strip():
            raise SkillGapValidationError("profile_id must be a non-empty string")
        skills_only = {key: value for key, value in profile.items() if key != "profile_id"}
        comparison = compare_careers(skills_only, requirements, selected_career=None)
        comparison_dict = comparison.to_dict()
        outputs.append({"profile_id": profile_id, "comparison": comparison_dict})
        comparisons.append((profile_id, comparison))
        by_id[profile_id] = skills_only
        for career_result in comparison.careers:
            csv_rows.append({
                "profile_id": profile_id, "career": career_result.career,
                "skill_coverage_pct": career_result.skill_coverage_pct,
                "coverage_status": career_result.coverage_status,
                "assessment_completeness_pct": career_result.assessment_completeness_pct,
                "assessed_skill_count": career_result.assessed_skill_count,
                "applicable_skill_count": career_result.applicable_skill_count,
                "skill_gaps": ";".join(career_result.skill_gaps),
                "top_assessed_gaps": ";".join(career_result.top_assessed_gaps),
                "definitive_order_available": comparison.definitive_order_available,
                "comparison_status": comparison.comparison_status,
            })
    payload = {"analysis_type": "deterministic_rule_based_skill_gap", "synthetic_examples": True, "profiles": outputs}
    (report_path / "example_analyses.json").write_text(json.dumps(payload, indent=2, allow_nan=False) + "\n", encoding="utf-8")
    pd.DataFrame(csv_rows).to_csv(report_path / "career_comparison.csv", index=False)
    lines = [
        "# Generated SkillGap example analysis summary", "",
        "These are actual deterministic calculations from the current illustrative requirements dataset.", "",
        "| Profile | Career | Coverage (%) | Assessment complete (%) | Assessed/applicable | Status | Top assessed gaps |",
        "|---|---|---:|---:|---:|---|---|",
    ]
    for row in csv_rows:
        coverage = "Unavailable" if row["skill_coverage_pct"] is None else f"{row['skill_coverage_pct']:.2f}"
        lines.append(f"| {row['profile_id']} | {row['career']} | {coverage} | {row['assessment_completeness_pct']:.2f} | {row['assessed_skill_count']}/{row['applicable_skill_count']} | {row['coverage_status']} | {row['top_assessed_gaps'] or 'None assessed'} |")
    lines += ["", "Coverage is partial when any applicable skill is unassessed. It is not a probability of employment, success, or ability.", "", "No prerequisite-aware learning order is implied by priority scores.", ""]
    summary_text = "\n".join(lines)
    summary_file = report_path / "skill_gap_summary.md"
    summary_file.write_text(summary_text, encoding="utf-8")
    if generate_visualizations and comparisons:
        chosen_id = "mixed_interests" if "mixed_interests" in by_id else next(iter(by_id))
        chosen_comparison = next(comparison for profile_id, comparison in comparisons if profile_id == chosen_id)
        selected_career = "Machine Learning Engineer"
        selected_analysis = chosen_comparison.selected_career_analysis or analyze_skill_gaps(by_id[chosen_id], selected_career, requirements)
        generate_skill_gap_visualizations(selected_analysis, chosen_comparison, report_path)
    target_summary = github_summary_path or os.environ.get("GITHUB_STEP_SUMMARY")
    if target_summary:
        append_github_summary(Path(target_summary), summary_text, report_path)
    return {"profiles": outputs, "comparison_rows": csv_rows, "summary_path": summary_file}


def append_github_summary(path: Path, skill_gap_summary: str, report_dir: Path) -> None:
    """Append actual Phase 4 metrics and aggregate Phase 5 results to the Actions summary."""
    sections = ["## Phase 5 example skill-gap results", skill_gap_summary]
    metrics_path = ROOT / "reports/ml/model_metrics.json"
    if metrics_path.is_file():
        metrics = json.loads(metrics_path.read_text(encoding="utf-8"))
        final = metrics["final_test"]
        sections.extend([
            "## Phase 4 selected model evaluation (untouched test partition)", "",
            f"Selected model: **{metrics['selected_model']}**; accuracy {final['accuracy']:.4f}; "
            f"macro F1 {final['macro_f1']:.4f}; weighted F1 {final['weighted_f1']:.4f}.", "",
        ])
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a", encoding="utf-8") as stream:
        stream.write("\n" + "\n".join(sections) + "\n")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    modes = parser.add_mutually_exclusive_group(required=True)
    modes.add_argument("--list-careers", action="store_true")
    modes.add_argument("--profile-json", type=Path)
    modes.add_argument("--examples", type=Path)
    parser.add_argument("--requirements", type=Path, default=DEFAULT_REQUIREMENTS_PATH)
    parser.add_argument("--career", choices=CAREERS)
    parser.add_argument("--compare", action="store_true")
    parser.add_argument("--output", type=Path)
    parser.add_argument("--report-dir", type=Path, default=DEFAULT_REPORT_DIR)
    parser.add_argument("--visualize", action="store_true")
    parser.add_argument("--github-summary", type=Path)
    args = parser.parse_args(argv)
    try:
        requirements = load_career_requirements(args.requirements)
        if args.list_careers:
            result: Any = {"supported_careers": list(list_supported_careers(requirements))}
        elif args.examples:
            result = run_example_analysis(args.examples, args.requirements, args.report_dir,
                                          generate_visualizations=args.visualize,
                                          github_summary_path=args.github_summary)
        else:
            if args.compare == (args.career is not None):
                parser.error("provide exactly one of --career <name> or --compare")
            raw_payload = json.loads(args.profile_json.read_text(encoding="utf-8"))
            one_profile = isinstance(raw_payload, dict) and "profiles" not in raw_payload
            profiles = _example_profiles(args.profile_json)
            if args.compare:
                from .career_comparison import compare_careers
                result = [compare_careers({k: v for k, v in profile.items() if k != "profile_id"}, requirements).to_dict() for profile in profiles]
            else:
                result = [analyze_skill_gaps({k: v for k, v in profile.items() if k != "profile_id"}, args.career, requirements).to_dict() for profile in profiles]
            if one_profile:
                result = result[0]
            if args.visualize:
                from .career_comparison import compare_careers
                from .skill_gap_visualization import generate_skill_gap_visualizations
                profile0 = profiles[0]
                comparison = compare_careers({k: v for k, v in profile0.items() if k != "profile_id"}, requirements, selected_career=args.career)
                analysis = comparison.selected_career_analysis if args.compare else analyze_skill_gaps({k: v for k, v in profile0.items() if k != "profile_id"}, args.career, requirements)
                if analysis is not None:
                    generate_skill_gap_visualizations(analysis, comparison, args.report_dir)
        serialized = json.dumps(result, indent=2, allow_nan=False, default=str)
        if args.output:
            args.output.parent.mkdir(parents=True, exist_ok=True)
            args.output.write_text(serialized + "\n", encoding="utf-8")
        print(serialized)
        return 0
    except (OSError, json.JSONDecodeError, CareerRequirementsError, SkillGapValidationError, ValueError) as exc:
        print(f"Skill gap analysis error: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
