"""Inspect the trusted trained classifier and its preprocessing pipeline."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from .data_validation import SKILLS
from .model_persistence import load_model


def inspect_model(model_dir: str | Path = "models") -> dict[str, Any]:
    model, metadata = load_model(model_dir)
    steps = getattr(model, "named_steps", {})
    classifier = steps.get("classifier")
    if classifier is None:
        raise ValueError("trained pipeline does not contain a 'classifier' step")
    # Public model inputs are the raw ordered skills; transformed feature names
    # can carry implementation prefixes and are reported separately.
    names = list(getattr(model, "feature_names_in_", SKILLS))
    try:
        transformed_names = [str(value) for value in model[:-1].get_feature_names_out()]
    except (AttributeError, TypeError, ValueError):
        transformed_names = names.copy()
    def describe(name: str, step: Any) -> dict[str, Any]:
        node: dict[str, Any] = {"name": name, "transformer": type(step).__name__}
        if hasattr(step, "named_steps"):
            node["steps"] = [describe(child_name, child) for child_name, child in step.named_steps.items()]
        if hasattr(step, "transformers_"):
            node["transformers"] = [
                {"name": child_name, "transformer": (child if isinstance(child, str) else type(child).__name__),
                 "columns": [str(column) for column in columns],
                 **({"details": describe(child_name, child)} if not isinstance(child, str) else {})}
                for child_name, child, columns in step.transformers_
            ]
        return node

    return {
        "model_name": metadata["model_name"],
        "classifier": type(classifier).__name__,
        "features": names,
        "transformed_feature_names": transformed_names,
        "feature_order_matches_schema": names == list(SKILLS),
        "classes": [str(value) for value in classifier.classes_],
        "preprocessing_steps": [describe(name, step) for name, step in steps.items() if name != "classifier"],
        "model_attributes": {
            "n_features_in": int(getattr(classifier, "n_features_in_", 0)),
            "coefficient_shape": list(classifier.coef_.shape) if hasattr(classifier, "coef_") else None,
            "feature_importances_count": int(len(classifier.feature_importances_)) if hasattr(classifier, "feature_importances_") else None,
            "iteration_count": [int(value) for value in classifier.n_iter_.reshape(-1)] if hasattr(classifier, "n_iter_") else None,
        },
        "supports_predict_proba": callable(getattr(model, "predict_proba", None)),
        "explanation_capabilities": {
            "tree_importance": hasattr(classifier, "feature_importances_"),
            "linear_coefficients": hasattr(classifier, "coef_"),
            "permutation_importance": True,
            "shap": _shap_available(),
        },
        "metadata": metadata,
    }


def _shap_available() -> bool:
    try:
        import shap  # noqa: F401
    except Exception:
        return False
    return True
