from __future__ import annotations

import pandas as pd
import pytest

from src.skillgap.data_validation import CAREERS, SKILLS
from src.skillgap.generate_dataset import generate_student_profiles
from src.skillgap.training_data import load_training_data, split_training_data


def test_feature_target_schema_and_provenance(tmp_path) -> None:
    frame = generate_student_profiles(students_per_career=8)
    path = tmp_path / "students.csv"; frame.to_csv(path, index=False)
    loaded, metadata = load_training_data(path)
    assert list(metadata["feature_names"]) == list(SKILLS)
    assert metadata["target_name"] == "career"
    assert metadata["synthetic_data"] is True and metadata["synthetic_rows"] == len(frame)
    assert metadata["sha256"]
    assert loaded["student_id"].is_unique


def test_stratified_split_is_reproducible_and_has_no_id_leakage() -> None:
    frame = generate_student_profiles(students_per_career=25)
    first = split_training_data(frame)
    second = split_training_data(frame)
    assert first["train_ids"] == second["train_ids"]
    assert first["test_ids"] == second["test_ids"]
    assert set(first["train_ids"]).isdisjoint(first["test_ids"])
    assert len(first["X_train"]) == 80 and len(first["X_test"]) == 20
    assert tuple(first["X_train"].columns) == SKILLS
    assert set(first["y_train"].value_counts()) == {20}
    assert set(first["y_test"].value_counts()) == {5}


def test_duplicate_identifiers_are_rejected_before_split() -> None:
    frame = generate_student_profiles(students_per_career=3)
    frame.loc[1, "student_id"] = frame.loc[0, "student_id"]
    with pytest.raises(ValueError, match="unique"):
        split_training_data(frame)


def test_missing_source_file_is_reported(tmp_path) -> None:
    with pytest.raises(FileNotFoundError):
        load_training_data(tmp_path / "missing.csv")
