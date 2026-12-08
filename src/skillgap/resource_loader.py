"""Loading, validating, and filtering the Phase 2 learning-resource catalog."""

from __future__ import annotations

from pathlib import Path
from math import isfinite

import pandas as pd

from .career_requirements import DEFAULT_REQUIREMENTS_PATH, get_career_requirements, load_career_requirements
from .data_validation import CAREERS, DIFFICULTIES, SKILLS, DatasetValidationError, validate_resources

ROOT = Path(__file__).resolve().parents[2]
DEFAULT_RESOURCE_PATH = ROOT / "data/raw/resources.csv"


class ResourceDataError(ValueError):
    """Raised for a missing, malformed, or invalid resource catalog."""


def validate_resource_frame(frame: pd.DataFrame) -> pd.DataFrame:
    if not isinstance(frame, pd.DataFrame):
        raise TypeError("resources must be provided as a pandas DataFrame")
    try:
        validate_resources(frame)
    except (DatasetValidationError, TypeError, ValueError) as exc:
        raise ResourceDataError(str(exc)) from exc
    return frame.copy()


def load_resources(source: str | Path | pd.DataFrame = DEFAULT_RESOURCE_PATH) -> pd.DataFrame:
    if isinstance(source, pd.DataFrame):
        return validate_resource_frame(source)
    path = Path(source)
    if not path.is_file():
        raise FileNotFoundError(f"learning resources file not found: {path}")
    try:
        frame = pd.read_csv(path)
    except (OSError, UnicodeError, pd.errors.ParserError, pd.errors.EmptyDataError) as exc:
        raise ResourceDataError(f"could not read learning resources file '{path}': {exc}") from exc
    return validate_resource_frame(frame)


def filter_resources(
    resources: pd.DataFrame,
    *, skill: str | None = None,
    difficulty: str | None = None,
    resource_type: str | None = None,
    max_hours: float | None = None,
    career: str | None = None,
    requirements: pd.DataFrame | str | Path | None = None,
) -> pd.DataFrame:
    frame = validate_resource_frame(resources)
    if skill is not None and skill not in SKILLS:
        raise ValueError(f"unsupported skill: {skill}")
    if difficulty is not None and difficulty not in DIFFICULTIES:
        raise ValueError(f"unsupported difficulty: {difficulty}")
    if resource_type is not None and (not isinstance(resource_type, str) or not resource_type.strip()):
        raise ValueError("resource_type must be a non-empty string")
    if career is not None and career not in CAREERS:
        raise ValueError(f"unsupported career: {career}")
    if max_hours is not None and (isinstance(max_hours, bool) or not isinstance(max_hours, (int, float)) or not isfinite(float(max_hours)) or max_hours <= 0):
        raise ValueError("max_hours must be a positive finite number")
    if skill is not None:
        frame = frame.loc[frame["skill"] == skill]
    if difficulty is not None:
        frame = frame.loc[frame["difficulty"] == difficulty]
    if resource_type is not None:
        frame = frame.loc[frame["resource_type"].str.casefold() == resource_type.casefold()]
    if max_hours is not None:
        frame = frame.loc[frame["estimated_hours"] <= max_hours]
    if career is not None:
        table = load_career_requirements(DEFAULT_REQUIREMENTS_PATH if requirements is None else requirements)
        applicable = set(get_career_requirements(table, career)["skill"])
        frame = frame.loc[frame["skill"].isin(applicable)]
    return frame.reset_index(drop=True)
