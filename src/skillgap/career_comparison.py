"""Compare deterministic coverage and gaps across every authored career."""

from __future__ import annotations

from typing import Any

import pandas as pd

from .analysis_schema import CareerComparison, CareerComparisonEntry, validate_skill_profile
from .career_requirements import validate_requirements_frame, validate_career_name
from .data_validation import CAREERS
from .skill_gap import CAREER_LIMITATIONS, analyze_skill_gaps


def compare_careers(
    profile: dict[str, Any], requirements: pd.DataFrame, *, selected_career: str | None = None,
) -> CareerComparison:
    """Analyze every career without using or overriding the ML model."""
    normalized = validate_skill_profile(profile)
    table = validate_requirements_frame(requirements)
    if selected_career is not None:
        selected_career = validate_career_name(selected_career)
    analyses = [analyze_skill_gaps(normalized, career, table) for career in CAREERS]
    entries: list[CareerComparisonEntry] = []
    for result in analyses:
        entries.append(CareerComparisonEntry(
            career=result.target_career,
            skill_coverage_pct=result.overall_skill_coverage.value_pct,
            coverage_status=result.overall_skill_coverage.status,
            assessment_completeness_pct=result.assessment_completeness.completeness_pct,
            assessed_skill_count=result.assessment_completeness.assessed_skill_count,
            applicable_skill_count=result.total_applicable_skill_count,
            skill_gaps=result.identified_skill_gaps,
            top_assessed_gaps=tuple(item.skill for item in result.priority_ranked_gaps[:3]),
            skill_analysis=result.skill_analysis,
        ))
    completeness = [item.assessment_completeness_pct for item in entries]
    varies = max(completeness) - min(completeness) > 1e-9
    incomplete = any(value < 100.0 - 1e-9 for value in completeness)
    all_coverage_available = all(item.skill_coverage_pct is not None for item in entries)
    exploration_order = tuple(item.career for item in sorted(
        entries, key=lambda item: (-(item.skill_coverage_pct or 0.0), CAREERS.index(item.career)),
    )) if all_coverage_available else None
    definitive = all_coverage_available and not incomplete
    if definitive:
        status = "complete_comparison"
        interpretation = "All applicable skills are assessed; ordering is by deterministic weighted coverage only."
        order = exploration_order
    elif all_coverage_available:
        status = "potentially_incomplete"
        interpretation = "Coverage order is exploratory only because assessments are incomplete; it is not a definitive career ranking."
        order = None
    else:
        status = "insufficient_assessment"
        interpretation = "At least one career has no assessed applicable scores; no career order is reported."
        order = None
    limitations = list(CAREER_LIMITATIONS)
    if varies:
        limitations.append("Assessment completeness differs across careers; coverage values may use different assessed skill subsets.")
    if incomplete:
        limitations.append("At least one career has unassessed applicable skills; the exploratory order is not definitive.")
    if not all_coverage_available:
        limitations.append("At least one career has no assessed applicable skills, so its coverage is unavailable.")
    selected = next((item for item in analyses if item.target_career == selected_career), None)
    return CareerComparison(
        comparison_status=status,
        completeness_varies_across_careers=varies,
        incomplete_assessments_present=incomplete,
        definitive_order_available=definitive,
        comparison_order=order,
        exploratory_coverage_order=exploration_order,
        order_interpretation=interpretation,
        careers=tuple(entries),
        selected_career_analysis=selected,
        limitations=tuple(limitations),
    )
