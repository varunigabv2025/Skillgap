from __future__ import annotations

import json

from src.skillgap.eda import PLOT_NAMES, dataset_audit, run_eda
from src.skillgap.generate_dataset import (
    generate_career_requirements, generate_learning_resources, generate_project_recommendations,
    generate_student_profiles,
)


def _datasets():
    return {
        "students": generate_student_profiles(students_per_career=5),
        "career_skills": generate_career_requirements(),
        "resources": generate_learning_resources(),
        "projects": generate_project_recommendations(),
    }


def test_audit_reports_shapes_and_intentional_requirement_gaps() -> None:
    audit = dataset_audit(_datasets())
    assert audit["tables"]["career_skills"]["rows"] == 36
    assert audit["career_skill_pairs"]["full_product_expected"] == 40
    assert len(audit["career_skill_pairs"]["intentionally_undefined"]) == 4


def test_eda_writes_all_figures_and_machine_readable_summaries(tmp_path) -> None:
    datasets = _datasets()
    result = run_eda(datasets["students"], tmp_path, datasets=datasets)
    assert result["summary"]["rows"] == 20
    assert json.loads((tmp_path / "eda_summary.json").read_text())["rows"] == 20
    assert json.loads((tmp_path / "dataset_audit.json").read_text())["tables"]["students"]["rows"] == 20
    assert all((tmp_path / name).is_file() for name in PLOT_NAMES)
