from __future__ import annotations

import pytest
from sklearn.pipeline import Pipeline

from src.skillgap.model_registry import MODEL_NAMES, build_classifier


@pytest.mark.parametrize("name", MODEL_NAMES)
def test_registry_builds_unfitted_pipelines(name: str) -> None:
    pipeline = build_classifier(name)
    assert isinstance(pipeline, Pipeline)
    assert list(pipeline.named_steps) == ["features", "classifier"]
    assert not hasattr(pipeline, "classes_")


def test_registry_rejects_unknown_model() -> None:
    with pytest.raises(ValueError, match="unknown model"):
        build_classifier("neural_network")
