from __future__ import annotations

import pandas as pd
import pytest

from src.skillgap.create_messy_data import create_messy_data
from src.skillgap.data_validation import SKILLS
from src.skillgap.generate_dataset import generate_student_profiles
from src.skillgap.preprocessing import preprocess_students, validate_cleaned_students


def test_messy_data_is_reproducible_and_preserves_source() -> None:
    source = generate_student_profiles(students_per_career=5)
    original = source.copy(deep=True)
    first, manifest = create_messy_data(source, seed=7)
    second, _ = create_messy_data(source, seed=7)
    pd.testing.assert_frame_equal(first, second)
    pd.testing.assert_frame_equal(source, original)
    assert len(first) == len(source) + 2
    assert manifest["controlled_corruptions"]["exact_duplicate_rows_added"] == 1


def test_preprocessing_canonicalizes_and_quarantines_bad_rows() -> None:
    source = generate_student_profiles(students_per_career=5)
    messy, _ = create_messy_data(source, seed=12)
    clean, quarantine, report = preprocess_students(messy)
    validate_cleaned_students(clean)
    assert len(clean) + len(quarantine) + report["exact_duplicate_rows_removed"] == len(messy)
    assert quarantine["quarantine_reason"].isin({"conflicting_student_id", "missing_career", "unknown_career"}).all()
    assert sum(report["invalid_numeric_values"].values()) >= 1
    assert sum(report["out_of_range_scores"].values()) >= 2
    assert clean["career"].isin({"Machine Learning Engineer", "Data Scientist", "Backend Developer", "Data Engineer"}).all()


def test_missing_skill_scores_are_preserved_for_later_imputation() -> None:
    frame = generate_student_profiles(students_per_career=3)
    frame.loc[0, "python"] = float("nan")
    clean, _, report = preprocess_students(frame)
    assert clean["python"].isna().sum() == 1
    assert report["validation"]["missing_features_allowed"] is True
    assert list(clean.columns) == ["student_id", *SKILLS, "career", "is_synthetic"]


def test_preprocessing_rejects_missing_required_column() -> None:
    frame = generate_student_profiles(students_per_career=2).drop(columns="python")
    with pytest.raises(ValueError, match="python"):
        preprocess_students(frame)
