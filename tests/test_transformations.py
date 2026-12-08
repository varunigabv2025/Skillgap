from __future__ import annotations

import pytest
from sklearn.compose import ColumnTransformer
import numpy as np
import pandas as pd

from src.skillgap.data_validation import SKILLS
from src.skillgap.generate_dataset import generate_student_profiles
from src.skillgap.transformations import build_feature_pipeline, select_model_features


def test_feature_selection_excludes_identifier_and_target() -> None:
    frame = generate_student_profiles(students_per_career=2)
    x, y = select_model_features(frame)
    assert tuple(x.columns) == SKILLS
    assert "student_id" not in x and "is_synthetic" not in x and "career" not in x
    assert y.name == "career"


@pytest.mark.parametrize("scaler", ["standard", "minmax", "none"])
def test_transformer_is_unfitted_and_transforms_with_stable_width(scaler: str) -> None:
    frame = generate_student_profiles(students_per_career=3)
    x, _ = select_model_features(frame)
    x.loc[0, "python"] = float("nan")
    pipeline = build_feature_pipeline(scaler=scaler)
    assert isinstance(pipeline, ColumnTransformer)
    assert not hasattr(pipeline, "transformers_")
    result = pipeline.fit_transform(x)
    assert result.shape == (len(x), len(SKILLS))


def test_unknown_scaler_and_forbidden_categorical_columns_are_rejected() -> None:
    with pytest.raises(ValueError, match="scaler"):
        build_feature_pipeline(scaler="robust")
    with pytest.raises(ValueError, match="cannot be model features"):
        build_feature_pipeline(categorical_columns=["career"])


def test_imputation_and_scaling_fit_on_training_partition_only() -> None:
    train = pd.DataFrame({column: [0.0, 10.0, 20.0] for column in SKILLS})
    train.loc[1, "python"] = np.nan
    test = pd.DataFrame({column: [1000.0] for column in SKILLS})
    pipeline = build_feature_pipeline(scaler="standard")
    pipeline.fit(train)
    numeric = pipeline.named_transformers_["numeric"]
    assert numeric.named_steps["imputer"].statistics_[0] == 10.0
    assert numeric.named_steps["scaler"].mean_[0] == 10.0
    transformed = pipeline.transform(test)
    assert transformed.shape == (1, len(SKILLS))
    assert transformed[0, 0] > 1.0
