from __future__ import annotations

import pandas as pd
import pytest

from src.skillgap.career_requirements import (
    CareerRequirementsError, get_career_requirements, get_skill_requirement,
    list_supported_careers, load_career_requirements, validate_requirements_frame,
)
from src.skillgap.data_validation import CAREERS, SKILLS
from src.skillgap.generate_dataset import generate_career_requirements


def test_requirement_table_loads_and_uses_consistent_skill_order(tmp_path) -> None:
    source = tmp_path / "career_skills.csv"
    generate_career_requirements().to_csv(source, index=False)
    frame = load_career_requirements(source)
    assert tuple(list_supported_careers(frame)) == CAREERS
    assert len(frame) == 36
    for career in CAREERS:
        selected = get_career_requirements(frame, career)
        assert list(selected["skill"]) == sorted(selected["skill"], key=SKILLS.index)


def test_undefined_career_skill_pair_is_not_converted_to_zero() -> None:
    frame = validate_requirements_frame(generate_career_requirements())
    result = get_skill_requirement(frame, "Machine Learning Engineer", "web_development")
    assert result is None
    assert not ((frame["career"] == "Machine Learning Engineer") & (frame["skill"] == "web_development")).any()


def test_invalid_career_skill_score_and_weight_are_rejected() -> None:
    frame = generate_career_requirements()
    invalid_career = frame.copy(); invalid_career.loc[0, "career"] = "Unlisted"
    with pytest.raises(CareerRequirementsError, match="unknown career"):
        validate_requirements_frame(invalid_career)
    invalid_skill = frame.copy(); invalid_skill.loc[0, "skill"] = "unlisted_skill"
    with pytest.raises(CareerRequirementsError, match="unknown skills"):
        validate_requirements_frame(invalid_skill)
    invalid_score = frame.copy(); invalid_score.loc[0, "required_score"] = 101
    with pytest.raises(CareerRequirementsError, match="between 0 and 100"):
        validate_requirements_frame(invalid_score)
    invalid_weight = frame.copy(); invalid_weight.loc[0, "importance_weight"] = -0.1
    with pytest.raises(CareerRequirementsError, match="non-negative"):
        validate_requirements_frame(invalid_weight)


def test_missing_or_malformed_requirement_file_fails_clearly(tmp_path) -> None:
    with pytest.raises(FileNotFoundError, match="not found"):
        load_career_requirements(tmp_path / "absent.csv")
    malformed = tmp_path / "malformed.csv"
    pd.DataFrame({"career": ["Data Scientist"]}).to_csv(malformed, index=False)
    with pytest.raises(CareerRequirementsError, match="missing columns"):
        load_career_requirements(malformed)
