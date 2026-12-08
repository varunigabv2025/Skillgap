from __future__ import annotations

from src.skillgap.career_comparison import compare_careers
from src.skillgap.career_requirements import validate_requirements_frame
from src.skillgap.data_validation import CAREERS, SKILLS
from src.skillgap.generate_dataset import generate_career_requirements
from src.skillgap.skill_gap import analyze_skill_gaps
from src.skillgap.skill_gap_visualization import PLOT_NAMES, generate_skill_gap_visualizations


def test_visualization_generation_marks_unassessed_values_without_zero_fill(tmp_path) -> None:
    requirements = validate_requirements_frame(generate_career_requirements())
    profile = {"python": 80, "sql": None, "statistics": 0}
    analysis = analyze_skill_gaps(profile, CAREERS[0], requirements)
    comparison = compare_careers(profile, requirements, selected_career=CAREERS[0])
    names = generate_skill_gap_visualizations(analysis, comparison, tmp_path)
    assert names == list(PLOT_NAMES)
    assert all((tmp_path / name).is_file() for name in names)
    python_item = analysis.skill_analysis[SKILLS.index("python")]
    sql_item = analysis.skill_analysis[SKILLS.index("sql")]
    assert python_item.current_proficiency == 80
    assert sql_item.current_proficiency is None
