from __future__ import annotations

import pytest

from src.skillgap.data_validation import CAREERS, SKILLS
from src.skillgap.generate_dataset import generate_student_profiles
from src.skillgap.model_persistence import ModelArtifactError, load_model, save_model, validate_model_metadata
from src.skillgap.model_registry import build_classifier
from src.skillgap.transformations import select_model_features


def _metadata():
    return {
        "model_name": "logistic_regression", "model_version": "0.1.0", "training_timestamp_utc": "2026-01-01T00:00:00+00:00",
        "feature_names": list(SKILLS), "career_labels": list(CAREERS), "training_dataset_size": 16,
        "dataset_sha256": "0" * 64, "random_seed": 42, "selected_hyperparameters": {"C": 1.0},
        "cross_validation_results": {}, "final_test_results": {}, "python_version": "3.12.0",
        "dependency_versions": {}, "synthetic_data_limitations": "Synthetic data only.",
    }


def test_pipeline_round_trip_and_metadata_validation(tmp_path) -> None:
    frame = generate_student_profiles(students_per_career=4)
    x, y = select_model_features(frame)
    model = build_classifier("logistic_regression").fit(x, y)
    save_model(model, _metadata(), tmp_path)
    loaded, metadata = load_model(tmp_path)
    assert metadata["feature_names"] == list(SKILLS)
    assert loaded.predict(x).tolist() == model.predict(x).tolist()


def test_missing_or_incompatible_artifacts_fail_clearly(tmp_path) -> None:
    with pytest.raises(FileNotFoundError):
        load_model(tmp_path)
    invalid = _metadata(); invalid["feature_names"] = list(reversed(SKILLS))
    with pytest.raises(ModelArtifactError, match="ordering"):
        validate_model_metadata(invalid)
