"""Load and validate the illustrative career skill requirements table."""

from __future__ import annotations

import argparse
from pathlib import Path

import pandas as pd

from .data_validation import CAREER_SKILL_COLUMNS, CAREERS, SKILLS, validate_career_requirements

ROOT = Path(__file__).resolve().parents[2]
DEFAULT_REQUIREMENTS_PATH = ROOT / "data/raw/career_skills.csv"


class CareerRequirementsError(ValueError):
    """Raised when career requirement inputs are missing or malformed."""


def validate_career_name(career: object) -> str:
    if not isinstance(career, str) or career not in CAREERS:
        raise CareerRequirementsError(f"unsupported career '{career}'; supported careers: {', '.join(CAREERS)}")
    return career


def validate_skill_name(skill: object) -> str:
    if not isinstance(skill, str) or skill not in SKILLS:
        raise CareerRequirementsError(f"unsupported skill '{skill}'; supported skills: {', '.join(SKILLS)}")
    return skill


def validate_requirements_frame(frame: pd.DataFrame) -> pd.DataFrame:
    if not isinstance(frame, pd.DataFrame):
        raise CareerRequirementsError("career requirements must be a pandas DataFrame")
    missing_columns = sorted(set(CAREER_SKILL_COLUMNS) - set(frame.columns))
    if missing_columns:
        raise CareerRequirementsError(f"career requirements missing columns: {', '.join(missing_columns)}")
    try:
        validate_career_requirements(frame)
    except (TypeError, ValueError) as exc:
        raise CareerRequirementsError(str(exc)) from exc
    missing_careers = [career for career in CAREERS if career not in set(frame["career"])]
    if missing_careers:
        raise CareerRequirementsError(f"career requirements missing career(s): {', '.join(missing_careers)}")
    # Return a copy in stable feature order; intentionally undefined pairs stay absent.
    order = {skill: index for index, skill in enumerate(SKILLS)}
    result = frame.loc[:, list(CAREER_SKILL_COLUMNS)].copy()
    result["_skill_order"] = result["skill"].map(order)
    result = result.sort_values(["career", "_skill_order"], kind="stable").drop(columns="_skill_order")
    return result.reset_index(drop=True)


def load_career_requirements(path: str | Path | pd.DataFrame = DEFAULT_REQUIREMENTS_PATH) -> pd.DataFrame:
    """Load the table from disk and apply the repository's data validation rules."""
    if isinstance(path, pd.DataFrame):
        return validate_requirements_frame(path)
    source = Path(path)
    if not source.is_file():
        raise FileNotFoundError(f"career requirements file not found: {source}")
    try:
        frame = pd.read_csv(source)
    except (OSError, pd.errors.ParserError, UnicodeError) as exc:
        raise CareerRequirementsError(f"cannot read career requirements file '{source}': {exc}") from exc
    return validate_requirements_frame(frame)


def list_supported_careers(requirements: pd.DataFrame) -> tuple[str, ...]:
    validated = validate_requirements_frame(requirements)
    present = set(validated["career"])
    return tuple(career for career in CAREERS if career in present)


def get_career_requirements(requirements: pd.DataFrame, career: str) -> pd.DataFrame:
    """Return applicable requirements only, in the shared skill feature order."""
    selected = validate_career_name(career)
    validated = validate_requirements_frame(requirements)
    rows = validated.loc[validated["career"] == selected].copy()
    if rows.empty:
        raise CareerRequirementsError(f"no requirements are defined for career '{selected}'")
    return rows.reset_index(drop=True)


def get_skill_requirement(requirements: pd.DataFrame, career: str, skill: str) -> dict[str, object] | None:
    """Return a single authored requirement, or None for an intentionally undefined pair."""
    selected_career = validate_career_name(career)
    selected_skill = validate_skill_name(skill)
    rows = get_career_requirements(requirements, selected_career)
    match = rows.loc[rows["skill"] == selected_skill]
    return None if match.empty else {key: value for key, value in match.iloc[0].to_dict().items()}


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--validate", type=Path, default=DEFAULT_REQUIREMENTS_PATH)
    args = parser.parse_args()
    requirements = load_career_requirements(args.validate)
    for career in list_supported_careers(requirements):
        print(f"{career}: {len(get_career_requirements(requirements, career))} applicable skills")
    print(f"Valid career requirements: {len(requirements)} rows")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
