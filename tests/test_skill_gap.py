from __future__ import annotations

import json

import pytest

from src.skillgap.analysis_schema import SkillGapValidationError
from src.skillgap.career_requirements import validate_requirements_frame
from src.skillgap.data_validation import CAREERS, SKILLS
from src.skillgap.generate_dataset import generate_career_requirements
from src.skillgap.skill_gap import PriorityThresholds, analyze_skill_gaps


@pytest.fixture
def requirements():
    return validate_requirements_frame(generate_career_requirements())


def _all_met_profile(requirements, career):
    rows = requirements.loc[requirements["career"] == career]
    return {row.skill: float(row.required_score) for row in rows.itertuples(index=False)}


def test_all_requirements_met_and_excess_are_separate(requirements) -> None:
    career = "Machine Learning Engineer"
    profile = _all_met_profile(requirements, career)
    result = analyze_skill_gaps(profile, career, requirements)
    assert result.overall_skill_coverage.value_pct == pytest.approx(100)
    assert result.identified_skill_gaps == ()
    profile["python"] += 10
    result = analyze_skill_gaps(profile, career, requirements)
    assert "python" in result.requirements_exceeded
    assert "python" not in result.identified_skill_gaps


def test_manually_calculated_weighted_coverage_and_no_cross_skill_offset(requirements) -> None:
    career = "Data Scientist"
    rows = requirements.loc[requirements["career"] == career].head(2)
    profile = {row.skill: float(row.required_score) / 2 for row in rows.itertuples(index=False)}
    result = analyze_skill_gaps(profile, career, requirements)
    weight_sum = float(rows["importance_weight"].sum())
    expected = 100 * sum(float(row.importance_weight) * .5 for row in rows.itertuples(index=False)) / weight_sum
    assert result.overall_skill_coverage.value_pct == pytest.approx(expected)
    first_skill = rows.iloc[0]["skill"]
    second_skill = rows.iloc[1]["skill"]
    capped_profile = profile | {first_skill: 100.0}
    capped = analyze_skill_gaps(capped_profile, career, requirements)
    assert capped.overall_skill_coverage.value_pct >= result.overall_skill_coverage.value_pct
    # Excess is capped at complete coverage for that skill, and cannot erase the other deficit.
    assert capped.skill_analysis[SKILLS.index(second_skill)].absolute_gap > 0


def test_zero_missing_and_partial_assessment_are_distinct(requirements) -> None:
    career = "Backend Developer"
    rows = requirements.loc[requirements["career"] == career]
    first, second = rows.iloc[0], rows.iloc[1]
    profile = {first["skill"]: 0.0, second["skill"]: None}
    result = analyze_skill_gaps(profile, career, requirements)
    first_result = result.skill_analysis[SKILLS.index(first["skill"])]
    second_result = result.skill_analysis[SKILLS.index(second["skill"])]
    assert first_result.current_proficiency == 0.0
    assert first_result.assessment_status == "zero_proficiency_below_requirement"
    assert first_result.absolute_gap == float(first["required_score"])
    assert second_result.current_proficiency is None
    assert second_result.assessment_status == "unassessed"
    assert result.overall_skill_coverage.status == "partial_assessment"
    assert result.assessment_completeness.completeness_pct < 100


def test_completely_unassessed_profile_has_no_coverage(requirements) -> None:
    result = analyze_skill_gaps({}, "Data Engineer", requirements)
    assert result.overall_skill_coverage.value_pct is None
    assert result.overall_skill_coverage.status == "unavailable"
    assert result.assessment_completeness.assessed_skill_count == 0
    assert len(result.unassessed_skills) == result.total_applicable_skill_count


def test_intentionally_undefined_skill_is_not_a_gap_or_zero_requirement(requirements) -> None:
    profile = {"web_development": 0}
    result = analyze_skill_gaps(profile, "Machine Learning Engineer", requirements)
    skill = result.skill_analysis[SKILLS.index("web_development")]
    assert skill.assessment_status == "not_applicable"
    assert skill.required_proficiency is None
    assert skill.absolute_gap is None
    assert "web_development" not in result.identified_skill_gaps


def test_zero_required_score_is_handled_without_division_by_zero(requirements) -> None:
    modified = requirements.copy()
    row_index = modified.index[modified["career"] == CAREERS[0]][0]
    skill = modified.loc[row_index, "skill"]
    modified.loc[row_index, "required_score"] = 0
    result = analyze_skill_gaps({skill: 30}, CAREERS[0], modified)
    item = result.skill_analysis[SKILLS.index(skill)]
    assert item.relative_gap == 0
    assert item.skill_coverage == 1
    assert item.absolute_gap == 0
    json.dumps(result.to_dict(), allow_nan=False)


@pytest.mark.parametrize("profile", [
    None, [1, 2], {"unknown_skill": 10}, {"python": True},
    {"python": "70"}, {"python": -1}, {"python": 101},
    {"python": float("nan")}, {"python": float("inf")},
])
def test_invalid_student_profiles_are_rejected(requirements, profile) -> None:
    with pytest.raises(SkillGapValidationError):
        analyze_skill_gaps(profile, "Data Scientist", requirements)


def test_invalid_career_and_priority_thresholds_are_rejected(requirements) -> None:
    with pytest.raises(ValueError, match="unsupported career"):
        analyze_skill_gaps({}, "Unlisted", requirements)
    with pytest.raises(ValueError, match="thresholds"):
        PriorityThresholds(high_min_score=2, medium_min_score=3)


def test_priority_ranking_ties_are_deterministic(requirements) -> None:
    career = "Data Engineer"
    modified = requirements.copy()
    indices = modified.index[modified["career"] == career]
    modified.loc[indices, "importance_weight"] = 1 / len(indices)
    profile = {skill: 0 for skill in SKILLS}
    one = analyze_skill_gaps(profile, career, modified)
    two = analyze_skill_gaps(profile, career, modified)
    ranked = [item.skill for item in one.priority_ranked_gaps]
    assert ranked == [item.skill for item in two.priority_ranked_gaps]
    assert ranked == sorted(ranked, key=SKILLS.index)
    assert len({round(item.priority_score, 8) for item in one.priority_ranked_gaps}) == 1
    json.dumps(one.to_dict(), allow_nan=False)
