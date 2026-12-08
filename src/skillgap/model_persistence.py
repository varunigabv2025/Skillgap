"""Persist and validate project-generated scikit-learn pipeline artifacts."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import joblib

from .data_validation import CAREERS, SKILLS

MODEL_FILENAME = "career_classifier.joblib"
METADATA_FILENAME = "model_metadata.json"
REQUIRED_METADATA = (
    "model_name", "model_version", "training_timestamp_utc", "feature_names",
    "career_labels", "training_dataset_size", "dataset_sha256", "random_seed",
    "selected_hyperparameters", "cross_validation_results", "final_test_results",
    "python_version", "dependency_versions", "synthetic_data_limitations",
)


class ModelArtifactError(ValueError):
    """Raised for missing, malformed, or incompatible model metadata/artifacts."""


def validate_model_metadata(metadata: Any, *, feature_names: tuple[str, ...] = tuple(SKILLS)) -> dict[str, Any]:
    if not isinstance(metadata, dict):
        raise ModelArtifactError("model metadata must be a JSON object")
    missing = [field for field in REQUIRED_METADATA if field not in metadata]
    if missing:
        raise ModelArtifactError(f"model metadata missing required field(s): {', '.join(missing)}")
    if tuple(metadata["feature_names"]) != tuple(feature_names):
        raise ModelArtifactError("model feature names or ordering are incompatible")
    if metadata["career_labels"] != list(CAREERS):
        raise ModelArtifactError("model career labels are incompatible")
    if not isinstance(metadata["training_dataset_size"], int) or metadata["training_dataset_size"] < 1:
        raise ModelArtifactError("training_dataset_size must be a positive integer")
    return metadata


def save_model(model: Any, metadata: dict[str, Any], output_dir: str | Path) -> tuple[Path, Path]:
    directory = Path(output_dir); directory.mkdir(parents=True, exist_ok=True)
    checked = validate_model_metadata(metadata)
    model_path, metadata_path = directory / MODEL_FILENAME, directory / METADATA_FILENAME
    model_tmp, metadata_tmp = model_path.with_suffix(".joblib.tmp"), metadata_path.with_suffix(".json.tmp")
    joblib.dump(model, model_tmp)
    metadata_tmp.write_text(json.dumps(checked, indent=2, allow_nan=False) + "\n", encoding="utf-8")
    model_tmp.replace(model_path); metadata_tmp.replace(metadata_path)
    return model_path, metadata_path


def load_model(model_dir: str | Path, *, feature_names: tuple[str, ...] = tuple(SKILLS)) -> tuple[Any, dict[str, Any]]:
    """Load only a trusted project-generated artifact after schema checks.

    Joblib uses pickle internally: never load a model from an untrusted source.
    """
    directory = Path(model_dir)
    model_path, metadata_path = directory / MODEL_FILENAME, directory / METADATA_FILENAME
    if not model_path.is_file() or not metadata_path.is_file():
        raise FileNotFoundError(f"model artifact pair not found under {directory}")
    try:
        metadata = validate_model_metadata(json.loads(metadata_path.read_text(encoding="utf-8")), feature_names=feature_names)
    except (json.JSONDecodeError, TypeError) as exc:
        raise ModelArtifactError(f"invalid model metadata: {exc}") from exc
    try:
        model = joblib.load(model_path)
    except Exception as exc:
        raise ModelArtifactError(f"cannot deserialize trusted model artifact: {exc}") from exc
    if not callable(getattr(model, "predict", None)):
        raise ModelArtifactError("saved artifact does not expose a prediction interface")
    fitted_features = getattr(model, "feature_names_in_", None)
    if fitted_features is None or tuple(fitted_features) != tuple(feature_names):
        raise ModelArtifactError("saved pipeline feature ordering does not match metadata")
    return model, metadata
