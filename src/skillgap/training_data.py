"""Prepare the original synthetic student dataset for leakage-safe modeling."""

from __future__ import annotations

import hashlib
from pathlib import Path
from typing import Any

import pandas as pd
from sklearn.model_selection import train_test_split

from .data_validation import CAREERS, SKILLS
from .preprocessing import preprocess_students, validate_cleaned_students
from .transformations import select_model_features

ROOT = Path(__file__).resolve().parents[2]
DEFAULT_DATASET = ROOT / "data/raw/students.csv"
RANDOM_SEED = 42
TEST_SIZE = 0.20


def load_training_data(path: str | Path = DEFAULT_DATASET) -> tuple[pd.DataFrame, dict[str, Any]]:
    """Load, preprocess, and validate original generated profiles and provenance."""
    dataset = Path(path)
    if not dataset.is_file():
        raise FileNotFoundError(f"Training dataset not found: {dataset}")
    raw = pd.read_csv(dataset)
    if "student_id" not in raw or raw["student_id"].isna().any() or raw["student_id"].duplicated().any():
        raise ValueError("training data must have present, unique student identifiers before preprocessing")
    clean, quarantined, quality_report = preprocess_students(raw)
    validate_cleaned_students(clean)
    if not quarantined.empty:
        raise ValueError("original training data contains rows requiring quarantine")
    if not clean["is_synthetic"].all():
        raise ValueError("training data must contain only explicitly synthetic student profiles")
    _, target = select_model_features(clean)
    if not target.isin(CAREERS).all():
        raise ValueError("training targets contain unsupported career categories")
    metadata = {
        "source_path": dataset.as_posix(),
        "sha256": hashlib.sha256(dataset.read_bytes()).hexdigest(),
        "dataset_rows": int(len(clean)),
        "feature_names": list(SKILLS),
        "target_name": "career",
        "career_labels": list(CAREERS),
        "synthetic_data": True,
        "synthetic_rows": int(clean["is_synthetic"].sum()),
        "preprocessing_report": quality_report,
    }
    return clean, metadata


def split_training_data(
    frame: pd.DataFrame, *, test_size: float = TEST_SIZE, random_seed: int = RANDOM_SEED,
) -> dict[str, Any]:
    """Make a deterministic stratified split and keep source IDs for audit checks."""
    if not 0 < test_size < 1:
        raise ValueError("test_size must be between 0 and 1")
    validate_cleaned_students(frame)
    if frame["student_id"].duplicated().any():
        raise ValueError("student identifiers must be unique before splitting")
    X, y = select_model_features(frame)
    ids_train, ids_test = train_test_split(
        frame["student_id"], test_size=test_size, random_state=random_seed, stratify=y,
    )
    train = frame.loc[ids_train.index].copy().reset_index(drop=True)
    test = frame.loc[ids_test.index].copy().reset_index(drop=True)
    train_ids, test_ids = set(train["student_id"]), set(test["student_id"])
    if train_ids & test_ids:
        raise RuntimeError("train and test student IDs overlap")
    train_X, train_y = select_model_features(train)
    test_X, test_y = select_model_features(test)
    return {
        "X_train": train_X, "X_test": test_X, "y_train": train_y, "y_test": test_y,
        "train_ids": train["student_id"].tolist(), "test_ids": test["student_id"].tolist(),
        "train_frame": train, "test_frame": test,
        "split_metadata": {
            "random_seed": random_seed, "test_size": test_size,
            "train_rows": len(train), "test_rows": len(test),
            "train_career_counts": {str(k): int(v) for k, v in train_y.value_counts().sort_index().items()},
            "test_career_counts": {str(k): int(v) for k, v in test_y.value_counts().sort_index().items()},
            "student_id_overlap": 0,
        },
    }
