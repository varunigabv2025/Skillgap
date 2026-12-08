from __future__ import annotations

import json

from src.skillgap.career_comparison import compare_careers
from src.skillgap.career_requirements import validate_requirements_frame
from src.skillgap.data_validation import CAREERS, SKILLS
from src.skillgap.generate_dataset import generate_career_requirements


def test_complete_assessment_comparison_has_actual_order_and_selected_analysis() -> None:
    requirements = validate_requirements_frame(generate_career_requirements())
    result = compare_careers({skill: 50 for skill in SKILLS}, requirements, selected_career=CAREERS[0])
    assert [item.career for item in result.careers] == list(CAREERS)
    assert result.definitive_order_available is True
    assert result.comparison_order is not None and len(result.comparison_order) == 4
    assert result.selected_career_analysis.target_career == CAREERS[0]
    json.dumps(result.to_dict(), allow_nan=False)


def test_partial_and_insufficient_comparison_are_not_definitive() -> None:
    requirements = validate_requirements_frame(generate_career_requirements())
    partial = compare_careers({"python": 80}, requirements)
    assert partial.comparison_status == "potentially_incomplete"
    assert partial.completeness_varies_across_careers is True
    assert partial.definitive_order_available is False
    assert partial.comparison_order is None
    assert partial.exploratory_coverage_order is not None
    empty = compare_careers({}, requirements)
    assert empty.comparison_status == "insufficient_assessment"
    assert empty.exploratory_coverage_order is None
    assert empty.definitive_order_available is False


def test_comparison_keeps_all_four_careers_explorable() -> None:
    requirements = validate_requirements_frame(generate_career_requirements())
    result = compare_careers({"python": 70, "sql": 65, "statistics": 60}, requirements)
    assert {item.career for item in result.careers} == set(CAREERS)
