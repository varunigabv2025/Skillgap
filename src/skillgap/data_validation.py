"""Validation rules for SkillGap's generated Phase 2 datasets."""

from __future__ import annotations

import argparse
from collections.abc import Mapping
from pathlib import Path

import numpy as np
import pandas as pd
from pandas.api.types import is_bool_dtype, is_integer_dtype, is_numeric_dtype

CAREERS = (
    "Machine Learning Engineer",
    "Data Scientist",
    "Backend Developer",
    "Data Engineer",
)

SKILLS = (
    "python",
    "sql",
    "statistics",
    "machine_learning",
    "deep_learning",
    "web_development",
    "data_structures",
    "cloud_computing",
    "database_management",
    "data_visualization",
)

STUDENT_COLUMNS = ("student_id", *SKILLS, "career", "is_synthetic")
CAREER_SKILL_COLUMNS = (
    "career",
    "skill",
    "required_score",
    "importance_weight",
    "requirement_source",
)
RESOURCE_COLUMNS = (
    "resource_id",
    "title",
    "skill",
    "difficulty",
    "resource_type",
    "url",
    "estimated_hours",
    "prerequisites",
    "source",
    "verification_status",
)
PROJECT_COLUMNS = (
    "project_id",
    "title",
    "description",
    "skills",
    "difficulty",
    "prerequisites",
    "estimated_hours",
    "relevant_careers",
)

DIFFICULTIES = ("beginner", "intermediate", "advanced")


class DatasetValidationError(ValueError):
    """Raised when a dataset violates one or more documented rules."""

    def __init__(self, dataset_name: str, errors: list[str]) -> None:
        self.dataset_name = dataset_name
        self.errors = errors
        details = "\n".join(f"- {error}" for error in errors)
        super().__init__(f"Invalid {dataset_name} dataset:\n{details}")


def _validate_frame(
    frame: pd.DataFrame,
    dataset_name: str,
    required_columns: tuple[str, ...],
) -> list[str]:
    if not isinstance(frame, pd.DataFrame):
        raise TypeError(f"{dataset_name} must be a pandas DataFrame, got {type(frame).__name__}.")
    missing_columns = [column for column in required_columns if column not in frame.columns]
    if missing_columns:
        raise DatasetValidationError(
            dataset_name,
            [f"missing required columns: {', '.join(missing_columns)}"],
        )
    missing_values = frame.loc[:, list(required_columns)].isna().sum()
    return [
        f"column '{column}' contains {int(count)} missing value(s)"
        for column, count in missing_values.items()
        if count
    ]


def _require_string_columns(
    frame: pd.DataFrame,
    columns: tuple[str, ...],
    errors: list[str],
) -> None:
    for column in columns:
        if column not in frame:
            continue
        non_strings = ~frame[column].map(lambda value: isinstance(value, str))
        if non_strings.any():
            errors.append(
                f"column '{column}' must contain strings; found "
                f"{frame.loc[non_strings, column].map(type).iloc[0].__name__}"
            )
        elif frame[column].str.strip().eq("").any():
            errors.append(f"column '{column}' must not contain blank strings")


def _parse_names(value: object, *, delimiter: str = ";") -> list[str]:
    if not isinstance(value, str):
        return []
    if value.strip().casefold() in {"", "none", "no prerequisites"}:
        return []
    return [item.strip() for item in value.split(delimiter) if item.strip()]


def validate_student_profiles(frame: pd.DataFrame) -> None:
    """Validate schema, types, score bounds, labels, and synthetic-only status."""
    errors = _validate_frame(frame, "students", STUDENT_COLUMNS)

    _require_string_columns(frame, ("student_id", "career"), errors)
    if frame["student_id"].duplicated().any():
        errors.append("student_id values must be unique")
    if not is_bool_dtype(frame["is_synthetic"].dtype):
        errors.append("column 'is_synthetic' must have boolean dtype")
    elif not frame["is_synthetic"].all():
        errors.append("every student record must be labeled is_synthetic=True")

    invalid_careers = sorted(
        str(value) for value in set(frame["career"].dropna()) - set(CAREERS)
    )
    if invalid_careers:
        errors.append(f"unknown career categories: {', '.join(invalid_careers)}")

    for skill in SKILLS:
        if not is_integer_dtype(frame[skill].dtype):
            errors.append(f"skill column '{skill}' must have integer dtype; found {frame[skill].dtype}")
            continue
        if not frame[skill].between(0, 100).all():
            errors.append(f"skill column '{skill}' scores must be between 0 and 100 inclusive")

    if errors:
        raise DatasetValidationError("students", errors)


def validate_career_requirements(frame: pd.DataFrame) -> None:
    """Validate careers, skills, scores, illustrative sources, and weights."""
    errors = _validate_frame(frame, "career_skills", CAREER_SKILL_COLUMNS)

    _require_string_columns(frame, ("career", "skill", "requirement_source"), errors)
    if not is_integer_dtype(frame["required_score"].dtype):
        errors.append("required_score must have integer dtype")
    elif not frame["required_score"].between(0, 100).all():
        errors.append("required_score values must be between 0 and 100 inclusive")
    if not is_numeric_dtype(frame["importance_weight"].dtype):
        errors.append("importance_weight must be numeric")
    else:
        if (frame["importance_weight"] < 0).any():
            errors.append("importance_weight values must be non-negative")
        sums = frame.groupby("career", dropna=False, sort=False)["importance_weight"].sum()
        for career, total in sums.items():
            if not np.isclose(total, 1.0, rtol=0.0, atol=1e-9):
                errors.append(f"importance weights for '{career}' sum to {total:.12g}; expected 1.0")

    invalid_careers = sorted(
        str(value) for value in set(frame["career"].dropna()) - set(CAREERS)
    )
    if invalid_careers:
        errors.append(f"unknown career categories: {', '.join(invalid_careers)}")
    invalid_skills = sorted(
        str(value) for value in set(frame["skill"].dropna()) - set(SKILLS)
    )
    if invalid_skills:
        errors.append(f"unknown skills: {', '.join(invalid_skills)}")
    if frame.duplicated(subset=["career", "skill"]).any():
        errors.append("each career/skill pair must be unique")
    if frame["requirement_source"].map(lambda value: isinstance(value, str)).all():
        if not frame["requirement_source"].str.casefold().str.contains("illustrative", na=False).all():
            errors.append("each requirement_source must label requirements as illustrative")
        if not frame["requirement_source"].str.casefold().str.contains(
            "not verified industry standards", na=False
        ).all():
            errors.append("each requirement_source must state that values are not verified industry standards")
    if errors:
        raise DatasetValidationError("career_skills", errors)


def validate_resources(frame: pd.DataFrame) -> None:
    """Validate resource records, URLs, difficulty labels, and skill references."""
    errors = _validate_frame(frame, "resources", RESOURCE_COLUMNS)

    string_columns = (
        "resource_id",
        "title",
        "skill",
        "difficulty",
        "resource_type",
        "url",
        "prerequisites",
        "source",
        "verification_status",
    )
    _require_string_columns(frame, string_columns, errors)
    if frame["resource_id"].duplicated().any():
        errors.append("resource_id values must be unique")
    if frame.duplicated(subset=["skill", "difficulty"]).any():
        errors.append("each skill/difficulty resource pair must be unique")
    invalid_skills = sorted(
        str(value) for value in set(frame["skill"].dropna()) - set(SKILLS)
    )
    if invalid_skills:
        errors.append(f"unknown skills: {', '.join(invalid_skills)}")
    invalid_difficulties = sorted(
        str(value) for value in set(frame["difficulty"].dropna()) - set(DIFFICULTIES)
    )
    if invalid_difficulties:
        errors.append(f"invalid difficulty values: {', '.join(invalid_difficulties)}")
    invalid_statuses = sorted(
        str(value)
        for value in set(frame["verification_status"].dropna()) - {"verified", "unverified"}
    )
    if invalid_statuses:
        errors.append(
            "verification_status must be 'verified' or 'unverified'; found "
            + ", ".join(invalid_statuses)
        )
    invalid_urls = frame.loc[~frame["url"].astype(str).str.match(r"^https?://\S+$"), "resource_id"]
    if not invalid_urls.empty:
        errors.append(f"resources must have an absolute HTTP(S) URL: {', '.join(invalid_urls.astype(str))}")
    if not is_numeric_dtype(frame["estimated_hours"].dtype):
        errors.append("estimated_hours must be numeric")
    elif (
        not np.isfinite(frame["estimated_hours"].to_numpy(dtype=float)).all()
        or (frame["estimated_hours"] <= 0).any()
    ):
        errors.append("estimated_hours values must be finite and greater than zero")
    expected_pairs = {(skill, difficulty) for skill in SKILLS for difficulty in DIFFICULTIES}
    present_pairs = set(zip(frame["skill"], frame["difficulty"], strict=False))
    missing_pairs = sorted(expected_pairs - present_pairs)
    if missing_pairs:
        formatted = ", ".join(f"{skill}/{difficulty}" for skill, difficulty in missing_pairs)
        errors.append(f"resources are missing skill/difficulty combinations: {formatted}")
    for _, row in frame.iterrows():
        unknown = sorted(set(_parse_names(row["prerequisites"])) - set(SKILLS))
        if unknown:
            errors.append(
                f"resource '{row['resource_id']}' has unknown prerequisite skill(s): {', '.join(unknown)}"
            )
    if errors:
        raise DatasetValidationError("resources", errors)


def validate_projects(frame: pd.DataFrame) -> None:
    """Validate project records and their skill/career references."""
    errors = _validate_frame(frame, "projects", PROJECT_COLUMNS)

    string_columns = (
        "project_id",
        "title",
        "description",
        "skills",
        "difficulty",
        "prerequisites",
        "relevant_careers",
    )
    _require_string_columns(frame, string_columns, errors)
    if frame["project_id"].duplicated().any():
        errors.append("project_id values must be unique")
    invalid_difficulties = sorted(
        str(value) for value in set(frame["difficulty"].dropna()) - set(DIFFICULTIES)
    )
    if invalid_difficulties:
        errors.append(f"invalid difficulty values: {', '.join(invalid_difficulties)}")
    if not is_numeric_dtype(frame["estimated_hours"].dtype):
        errors.append("estimated_hours must be numeric")
    elif (
        not np.isfinite(frame["estimated_hours"].to_numpy(dtype=float)).all()
        or (frame["estimated_hours"] <= 0).any()
    ):
        errors.append("estimated_hours values must be finite and greater than zero")

    for _, row in frame.iterrows():
        project_id = row["project_id"]
        skills = _parse_names(row["skills"])
        if not skills:
            errors.append(f"project '{project_id}' must reference at least one skill")
        unknown_skills = sorted(set(skills) - set(SKILLS))
        if unknown_skills:
            errors.append(f"project '{project_id}' has unknown skills: {', '.join(unknown_skills)}")
        unknown_prerequisites = sorted(set(_parse_names(row["prerequisites"])) - set(SKILLS))
        if unknown_prerequisites:
            errors.append(
                f"project '{project_id}' has unknown prerequisite skill(s): {', '.join(unknown_prerequisites)}"
            )
        relevant_careers = _parse_names(row["relevant_careers"])
        invalid_careers = sorted(set(relevant_careers) - set(CAREERS))
        if invalid_careers:
            errors.append(f"project '{project_id}' has unknown careers: {', '.join(invalid_careers)}")
        if not relevant_careers:
            errors.append(f"project '{project_id}' must reference at least one career")
    if errors:
        raise DatasetValidationError("projects", errors)


def validate_datasets(datasets: Mapping[str, pd.DataFrame]) -> None:
    """Validate all four datasets and their shared career/skill references."""
    expected_names = {"students", "career_skills", "resources", "projects"}
    missing = sorted(expected_names - set(datasets))
    if missing:
        raise ValueError(f"datasets mapping is missing: {', '.join(missing)}")

    validate_student_profiles(datasets["students"])
    validate_career_requirements(datasets["career_skills"])
    validate_resources(datasets["resources"])
    validate_projects(datasets["projects"])

    requirements = datasets["career_skills"]
    students = datasets["students"]
    resources = datasets["resources"]
    projects = datasets["projects"]
    errors: list[str] = []

    for name, frame in (("students", students), ("career_skills", requirements)):
        absent_careers = sorted(set(CAREERS) - set(frame["career"]))
        if absent_careers:
            errors.append(f"{name} is missing career category/categories: {', '.join(absent_careers)}")

    referenced_skills = set(requirements["skill"])
    for skill in SKILLS:
        if skill not in referenced_skills:
            errors.append(f"career requirements do not define skill '{skill}'")
        if skill not in set(resources["skill"]):
            errors.append(f"resources dataset does not cover skill '{skill}'")

    project_skills = {skill for value in projects["skills"] for skill in _parse_names(value)}
    if not project_skills.issubset(referenced_skills):
        errors.append("projects reference skills absent from career_skills")
    project_careers = {
        career for value in projects["relevant_careers"] for career in _parse_names(value)
    }
    if not project_careers.issubset(set(requirements["career"])):
        errors.append("projects reference careers absent from career_skills")
    for career in CAREERS:
        for difficulty in DIFFICULTIES:
            if not projects.loc[
                projects["difficulty"] == difficulty,
                "relevant_careers",
            ].map(lambda value: career in _parse_names(value)).any():
                errors.append(f"projects do not cover career '{career}' at difficulty '{difficulty}'")

    if errors:
        raise DatasetValidationError("cross-dataset references", errors)


def validate_dataset_files(data_dir: str | Path) -> dict[str, pd.DataFrame]:
    """Load the four CSVs from a directory, validate them, and return them."""
    directory = Path(data_dir)
    names = ("students", "career_skills", "resources", "projects")
    paths = {name: directory / f"{name}.csv" for name in names}
    absent = [str(path) for path in paths.values() if not path.is_file()]
    if absent:
        raise FileNotFoundError(f"Required dataset CSV file(s) not found: {', '.join(absent)}")
    datasets = {name: pd.read_csv(path) for name, path in paths.items()}
    validate_datasets(datasets)
    return datasets


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Validate the generated SkillGap CSV datasets.")
    parser.add_argument(
        "--data-dir",
        type=Path,
        default=Path(__file__).resolve().parents[2] / "data" / "raw",
        help="Directory containing students.csv, career_skills.csv, resources.csv, projects.csv.",
    )
    args = parser.parse_args(argv)
    datasets = validate_dataset_files(args.data_dir)
    for name, frame in datasets.items():
        print(f"{name}: valid ({len(frame)} rows, {len(frame.columns)} columns)")
    print("All dataset validation checks passed.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
