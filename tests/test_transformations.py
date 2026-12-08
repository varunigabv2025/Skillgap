from __future__ import annotations

import pytest
from sklearn.compose import ColumnTransformer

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
