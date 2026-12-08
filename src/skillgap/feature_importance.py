"""Native, model-specific global feature importance summaries."""

from __future__ import annotations

from typing import Any

import numpy as np

from .data_validation import SKILLS


def extract_global_importance(model: Any, feature_names: tuple[str, ...] = tuple(SKILLS)) -> dict[str, Any]:
    classifier = model.named_steps["classifier"]
    if hasattr(classifier, "feature_importances_"):
        values = np.asarray(classifier.feature_importances_, dtype=float)
        method = "impurity-based feature_importances_"
        interpretation = "Relative impurity reduction; not causal and may favor high-cardinality features."
        classes: dict[str, list[dict[str, Any]]] = {}
    elif hasattr(classifier, "coef_"):
        coefficients = np.asarray(classifier.coef_, dtype=float)
        values = np.mean(np.abs(coefficients), axis=0)
        method = "mean absolute linear coefficient magnitude"
        interpretation = "Coefficient magnitude is conditional on the fitted model and feature scaling; it is not causal."
        classes = {
            str(label): _rank(feature_names, row, signed=True)
            for label, row in zip(classifier.classes_, coefficients)
        } if len(coefficients) == len(classifier.classes_) else {}
    else:
        return {"method": None, "items": [], "class_specific": {}, "supported": False,
                "interpretation": "This classifier has no native global importance attribute."}
    return {"method": method, "items": _rank(feature_names, values), "class_specific": classes,
            "supported": True, "interpretation": interpretation}


def _rank(names: tuple[str, ...] | list[str], values: Any, *, signed: bool = False) -> list[dict[str, Any]]:
    array = np.asarray(values, dtype=float).reshape(-1)
    if len(array) != len(names) or not np.isfinite(array).all():
        raise ValueError("importance values must be finite and align with feature names")
    return [{"feature": str(names[i]), "importance": float(array[i]), "rank": rank + 1}
            for rank, i in enumerate(sorted(range(len(array)), key=lambda j: (-abs(array[j]) if signed else -array[j], str(names[j]))))]
