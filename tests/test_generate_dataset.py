from __future__ import annotations

import pandas as pd
import pytest

from src.skillgap.data_validation import CAREERS, DIFFICULTIES, SKILLS, validate_dataset_files
from src.skillgap.generate_dataset import (
    generate_all_datasets,
    generate_career_requirements,
    generate_dataset_summary,
    generate_learning_resources,
    generate_project_recommendations,
    generate_student_profiles,
)


def test_student_profiles_are_reproducible_and_seeded() -> None:
    first = generate_student_profiles(students_per_career=8, seed=42)
    second = generate_student_profiles(students_per_career=8, seed=42)
    different_seed = generate_student_profiles(students_per_career=8, seed=43)

    pd.testing.assert_frame_equal(first, second)
    assert not first.equals(different_seed)


def test_default_student_dataset_has_1000_balanced_synthetic_profiles() -> None:
    students = generate_student_profiles()

    assert students.shape == (1000, 13)
    assert students["career"].value_counts().to_dict() == {career: 250 for career in CAREERS}
    assert students["student_id"].is_unique
    assert students["is_synthetic"].all()
    assert students.loc[:, list(SKILLS)].apply(lambda column: column.between(0, 100).all()).all()
    assert all(pd.api.types.is_integer_dtype(students[skill]) for skill in SKILLS)


def test_generated_catalogs_cover_skills_roles_and_difficulties() -> None:
    requirements = generate_career_requirements()
    resources = generate_learning_resources()
    projects = generate_project_recommendations()

    assert set(requirements["career"]) == set(CAREERS)
    assert set(requirements["skill"]) == set(SKILLS)
    assert requirements.groupby("career")["importance_weight"].sum().round(10).eq(1).all()
    assert len(resources) == len(SKILLS) * len(DIFFICULTIES)
    assert set(resources["skill"]) == set(SKILLS)
    assert set(resources["difficulty"]) == set(DIFFICULTIES)
    assert resources["resource_id"].is_unique
    assert set(resources["verification_status"]) <= {"verified", "unverified"}
    assert len(projects) >= 24
    assert set(projects["difficulty"]) == set(DIFFICULTIES)
    assert projects["project_id"].is_unique
    for career in CAREERS:
        assert projects["relevant_careers"].str.split(";").apply(lambda values: career in values).any()


@pytest.mark.parametrize("value", [0, -1, 2.5, True])
def test_student_generator_rejects_invalid_profile_counts(value: object) -> None:
    with pytest.raises(ValueError, match="students_per_career"):
        generate_student_profiles(students_per_career=value)  # type: ignore[arg-type]


@pytest.mark.parametrize("seed", [-1, 3.5, True])
def test_student_generator_rejects_invalid_seed(seed: object) -> None:
    with pytest.raises(ValueError, match="seed"):
        generate_student_profiles(seed=seed)  # type: ignore[arg-type]


def test_all_datasets_export_to_csv_and_validate_after_reload(tmp_path) -> None:
    datasets = generate_all_datasets(
        tmp_path,
        students_per_career=5,
        seed=17,
    )
    reloaded = validate_dataset_files(tmp_path)

    assert {path.name for path in tmp_path.glob("*.csv")} == {
        "students.csv",
        "career_skills.csv",
        "resources.csv",
        "projects.csv",
    }
    assert reloaded["students"].shape == (20, 13)
    assert len(reloaded["career_skills"]) == len(datasets["career_skills"])
    assert reloaded["students"]["is_synthetic"].all()


def test_summary_reports_dimensions_and_synthetic_count() -> None:
    datasets = {
        "students": generate_student_profiles(students_per_career=2),
        "career_skills": generate_career_requirements(),
        "resources": generate_learning_resources(),
        "projects": generate_project_recommendations(),
    }

    summary = generate_dataset_summary(datasets)

    assert summary["students"]["rows"] == 8
    assert summary["students"]["is_synthetic_count"] == 8
    assert summary["students"]["career_counts"] == {career: 2 for career in CAREERS}
    assert summary["students"]["skill_score_summary"]["python"]["minimum"] >= 0
    assert summary["students"]["skill_score_summary"]["python"]["maximum"] <= 100
