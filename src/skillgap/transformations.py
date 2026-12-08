"""Leakage-aware, reusable feature preprocessing pipeline builders."""

from __future__ import annotations

from collections.abc import Sequence

import pandas as pd
from sklearn.compose import ColumnTransformer
from sklearn.impute import SimpleImputer
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import MinMaxScaler, OneHotEncoder, StandardScaler

from .data_validation import SKILLS

TARGET_COLUMN = "career"
EXCLUDED_COLUMNS = ("student_id", "is_synthetic")
MODEL_FEATURE_COLUMNS = tuple(SKILLS)


def select_model_features(frame: pd.DataFrame) -> tuple[pd.DataFrame, pd.Series]:
    """Return ordered skill features and career labels, excluding identifiers/metadata."""
    missing = sorted(set((*MODEL_FEATURE_COLUMNS, TARGET_COLUMN)) - set(frame.columns))
    if missing:
        raise ValueError(f"model data missing required columns: {', '.join(missing)}")
    return frame.loc[:, list(MODEL_FEATURE_COLUMNS)].copy(), frame[TARGET_COLUMN].copy()


def build_feature_pipeline(
    *, scaler: str = "standard", categorical_columns: Sequence[str] = (),
) -> ColumnTransformer:
    """Build an unfitted transformer; fit only after splitting training data."""
    if scaler not in {"standard", "minmax", "none"}:
        raise ValueError("scaler must be 'standard', 'minmax', or 'none'")
    categories = tuple(categorical_columns)
    if set(categories) & set((*EXCLUDED_COLUMNS, TARGET_COLUMN)):
        raise ValueError("identifiers, synthetic flag, and target cannot be model features")
    unknown = set(categories) - set(MODEL_FEATURE_COLUMNS)
    if unknown:
        raise ValueError(f"unsupported categorical feature(s): {', '.join(sorted(unknown))}")
    numeric = [column for column in MODEL_FEATURE_COLUMNS if column not in categories]
    scale = {"standard": StandardScaler(), "minmax": MinMaxScaler(), "none": "passthrough"}[scaler]
    numeric_pipe = Pipeline([("imputer", SimpleImputer(strategy="median", keep_empty_features=True)), ("scaler", scale)])
    transformers: list[tuple[str, object, list[str]]] = [("numeric", numeric_pipe, numeric)]
    if categories:
        categorical_pipe = Pipeline([
            ("imputer", SimpleImputer(strategy="most_frequent")),
            ("onehot", OneHotEncoder(handle_unknown="ignore", sparse_output=False)),
        ])
        transformers.append(("categorical", categorical_pipe, list(categories)))
    # No call to fit occurs here: callers must fit this on their training split.
    return ColumnTransformer(transformers, remainder="drop", verbose_feature_names_out=False)
