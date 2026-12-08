from __future__ import annotations

import pandas as pd
import pytest

from src.skillgap.data_validation import (
    CAREERS,
    DatasetValidationError,
    validate_career_requirements,
    validate_datasets,
    validate_projects,
    validate_resources,
    validate_student_profiles,
)
from src.skillgap.generate_dataset import (
    generate_career_requirements,
    generate_learning_resources,
    generate_project_recommendations,
    generate_student_profiles,
)


@pytest.fixture
def datasets() -> dict[str, pd.DataFrame]:
    return {
        "students": generate_student_profiles(students_per_career=3),
        "career_skills": generate_career_requirements(),
        "resources": generate_learning_resources(),
        "projects": generate_project_recommendations(),
    }


def test_all_generated_dataframes_pass_cross_dataset_validation(
    datasets: dict[str, pd.DataFrame],
) -> None:
    validate_datasets(datasets)


def test_student_validator_reports_missing_columns(
    datasets: dict[str, pd.DataFrame],
) -> None:
    with pytest.raises(DatasetValidationError, match="missing required columns.*python"):
        validate_student_profiles(datasets["students"].drop(columns="python"))


def test_student_validator_rejects_out_of_range_scores(
    datasets: dict[str, pd.DataFrame],
) -> None:
    datasets["students"].loc[0, "python"] = 101
    with pytest.raises(DatasetValidationError, match="between 0 and 100"):
        validate_student_profiles(datasets["students"])


def test_student_validator_rejects_non_integer_skill_scores(
    datasets: dict[str, pd.DataFrame],
) -> None:
    datasets["students"]["python"] = datasets["students"]["python"].astype(float)
    with pytest.raises(DatasetValidationError, match="integer dtype"):
        validate_student_profiles(datasets["students"])


def test_student_validator_rejects_duplicate_ids_missing_values_and_non_synthetic_rows(
    datasets: dict[str, pd.DataFrame],
) -> None:
    students = datasets["students"]
    students.loc[1, "student_id"] = students.loc[0, "student_id"]
    students.loc[2, "sql"] = pd.NA
    students.loc[3, "is_synthetic"] = False

    with pytest.raises(DatasetValidationError) as error:
        validate_student_profiles(students)

    message = str(error.value)
    assert "student_id values must be unique" in message
    assert "sql" in message and "missing value" in message
    assert "is_synthetic=True" in message


def test_student_validator_rejects_unknown_career(
    datasets: dict[str, pd.DataFrame],
) -> None:
    datasets["students"].loc[0, "career"] = "Unlisted Career"
    with pytest.raises(DatasetValidationError, match="unknown career"):
        validate_student_profiles(datasets["students"])


def test_requirement_validator_enforces_normalized_nonnegative_weights(
    datasets: dict[str, pd.DataFrame],
) -> None:
    requirements = datasets["career_skills"]
    requirements.loc[0, "importance_weight"] = -0.5
    with pytest.raises(DatasetValidationError, match="non-negative"):
        validate_career_requirements(requirements)


def test_requirement_validator_requires_illustrative_source_label(
    datasets: dict[str, pd.DataFrame],
) -> None:
    datasets["career_skills"].loc[0, "requirement_source"] = "Industry standard"
    with pytest.raises(DatasetValidationError, match="illustrative"):
        validate_career_requirements(datasets["career_skills"])


def test_resource_validator_rejects_invalid_skill_url_and_status(
    datasets: dict[str, pd.DataFrame],
) -> None:
    resources = datasets["resources"]
    resources.loc[0, "skill"] = "unknown_skill"
    resources.loc[1, "url"] = "not-a-url"
    resources.loc[2, "verification_status"] = "assumed"
    with pytest.raises(DatasetValidationError) as error:
        validate_resources(resources)
    assert "unknown skills" in str(error.value)
    assert "HTTP(S) URL" in str(error.value)
    assert "verification_status" in str(error.value)


def test_project_validator_rejects_unknown_references(
    datasets: dict[str, pd.DataFrame],
) -> None:
    projects = datasets["projects"]
    projects.loc[0, "skills"] = "python;unknown_skill"
    projects.loc[1, "relevant_careers"] = "Unlisted Career"
    with pytest.raises(DatasetValidationError) as error:
        validate_projects(projects)
    assert "unknown skills" in str(error.value)
    assert "unknown careers" in str(error.value)


def test_cross_dataset_validator_requires_resource_coverage(
    datasets: dict[str, pd.DataFrame],
) -> None:
    datasets["resources"] = datasets["resources"].loc[
        datasets["resources"]["skill"] != "deep_learning"
    ]
    with pytest.raises(
        DatasetValidationError,
        match="missing skill/difficulty combinations: deep_learning",
    ):
        validate_datasets(datasets)


def test_cross_dataset_validator_requires_all_career_categories(
    datasets: dict[str, pd.DataFrame],
) -> None:
    datasets["students"] = datasets["students"].loc[
        datasets["students"]["career"] != CAREERS[0]
    ]
    with pytest.raises(DatasetValidationError, match="students is missing career category"):
        validate_datasets(datasets)
