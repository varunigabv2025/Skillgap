"""Loading, validating, and filtering the Phase 2 practical-project catalog."""

from __future__ import annotations

from pathlib import Path
from math import isfinite

import pandas as pd

from .data_validation import CAREERS, DIFFICULTIES, DatasetValidationError, validate_projects

ROOT = Path(__file__).resolve().parents[2]
DEFAULT_PROJECT_PATH = ROOT / "data/raw/projects.csv"


class ProjectDataError(ValueError):
    """Raised for a missing, malformed, or invalid project catalog."""


def validate_project_frame(frame: pd.DataFrame) -> pd.DataFrame:
    if not isinstance(frame, pd.DataFrame):
        raise TypeError("projects must be provided as a pandas DataFrame")
    try:
        validate_projects(frame)
    except (DatasetValidationError, TypeError, ValueError) as exc:
        raise ProjectDataError(str(exc)) from exc
    return frame.copy()


def load_projects(source: str | Path | pd.DataFrame = DEFAULT_PROJECT_PATH) -> pd.DataFrame:
    if isinstance(source, pd.DataFrame):
        return validate_project_frame(source)
    path = Path(source)
    if not path.is_file():
        raise FileNotFoundError(f"projects file not found: {path}")
    try:
        frame = pd.read_csv(path)
    except (OSError, UnicodeError, pd.errors.ParserError, pd.errors.EmptyDataError) as exc:
        raise ProjectDataError(f"could not read projects file '{path}': {exc}") from exc
    return validate_project_frame(frame)


def filter_projects(
    projects: pd.DataFrame,
    *, skill: str | None = None,
    difficulty: str | None = None,
    career: str | None = None,
    max_hours: float | None = None,
) -> pd.DataFrame:
    frame = validate_project_frame(projects)
    if difficulty is not None and difficulty not in DIFFICULTIES:
        raise ValueError(f"unsupported difficulty: {difficulty}")
    if career is not None and career not in CAREERS:
        raise ValueError(f"unsupported career: {career}")
    if skill is not None:
        from .data_validation import SKILLS
        if skill not in SKILLS:
            raise ValueError(f"unsupported skill: {skill}")
    if max_hours is not None and (isinstance(max_hours, bool) or not isinstance(max_hours, (int, float)) or not isfinite(float(max_hours)) or max_hours <= 0):
        raise ValueError("max_hours must be a positive finite number")
    if skill is not None:
        frame = frame.loc[frame["skills"].map(lambda value: skill in {item.strip() for item in value.split(";")})]
    if difficulty is not None:
        frame = frame.loc[frame["difficulty"] == difficulty]
    if career is not None:
        frame = frame.loc[frame["relevant_careers"].map(lambda value: career in {item.strip() for item in value.split(";")})]
    if max_hours is not None:
        frame = frame.loc[frame["estimated_hours"] <= max_hours]
    return frame.reset_index(drop=True)
