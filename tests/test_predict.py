from __future__ import annotations

import json
from pathlib import Path

import pytest

from src.skillgap.data_validation import CAREERS, SKILLS
from src.skillgap.generate_dataset import generate_student_profiles
from src.skillgap.model_persistence import save_model
from src.skillgap.model_registry import build_classifier
from src.skillgap.predict import ModelUnavailableError, PredictionInputError, predict_profiles, validate_profile
from src.skillgap.transformations import select_model_features

def _metadata():
    return {
        "model_name": "logistic_regression", "model_version": "0.1.0", "training_timestamp_utc": "2026-01-01T00:00:00+00:00",
        "feature_names": list(SKILLS), "career_labels": list(CAREERS), "training_dataset_size": 16,
        "dataset_sha256": "0" * 64, "random_seed": 42, "selected_hyperparameters": {"C": 1.0},
        "cross_validation_results": {}, "final_test_results": {}, "python_version": "3.12.0",
        "dependency_versions": {}, "synthetic_data_limitations": "Synthetic data only.",
    }


def _fitted_model(tmp_path):
    frame = generate_student_profiles(students_per_career=6)
    x, y = select_model_features(frame)
    model = build_classifier("logistic_regression").fit(x, y)
    save_model(model, _metadata(), tmp_path)


def test_single_prediction_handles_missing_but_distinguishes_zero(tmp_path) -> None:
    _fitted_model(tmp_path)
    result = predict_profiles({"python": 0, "sql": 50, "statistics": None, "machine_learning": 20}, model_dir=tmp_path)
    assert result["synthetic_data"] is True
    assert result["assessed_skill_count"] == 3


def test_insufficient_skill_information_is_rejected(tmp_path) -> None:
    _fitted_model(tmp_path)
    with pytest.raises(PredictionInputError, match="at least 3"):
        predict_profiles({"python": 70, "sql": None}, model_dir=tmp_path)


@pytest.mark.parametrize("profile", [
    {"python": 101, "sql": 30, "statistics": 20},
    {"python": -1, "sql": 30, "statistics": 20},
    {"python": True, "sql": 30, "statistics": 20},
    {"python": "high", "sql": 30, "statistics": 20},
    {"python": 80, "sql": 30, "statistics": 20, "career": "Data Scientist"},
])
def test_invalid_score_types_ranges_and_features_are_rejected(profile) -> None:
    with pytest.raises(PredictionInputError):
        validate_profile(profile)


def test_batch_prediction_and_example_profile_ids(tmp_path) -> None:
    _fitted_model(tmp_path)
    examples = json.loads((Path(__file__).parents[1] / "examples/student_profiles.json").read_text())
    results = predict_profiles(examples["profiles"], model_dir=tmp_path)
    assert len(results) == 8
    assert results[0]["profile_id"] == "ml_oriented"
    assert results[0]["feature_order"] == list(SKILLS)
    assert len(results[0]["ranked_class_scores"]) == 4


def test_missing_model_fails_gracefully(tmp_path) -> None:
    with pytest.raises(ModelUnavailableError, match="missing or incompatible"):
        predict_profiles({"python": 1, "sql": 2, "statistics": 3}, model_dir=tmp_path)
