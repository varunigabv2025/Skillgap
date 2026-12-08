"""Bounded one-feature sensitivity checks using the unchanged trained pipeline."""

from __future__ import annotations

from typing import Any

import pandas as pd


def analyze_sensitivity(model: Any, profile: dict[str, float | None], *,
                        perturbations: tuple[int, ...] = (-10, -5, 5, 10)) -> dict[str, Any]:
    features = list(model.feature_names_in_)
    original = pd.DataFrame([{key: profile.get(key) for key in features}], columns=features)
    original_label = str(model.predict(original)[0])
    original_scores = model.predict_proba(original)[0] if callable(getattr(model, "predict_proba", None)) else None
    changes = []
    for feature in features:
        score = profile.get(feature)
        if score is None:
            continue
        if not isinstance(score, (int, float)) or not 0 <= score <= 100:
            raise ValueError(f"{feature} must be a number between 0 and 100 or null")
        for delta in perturbations:
            changed_score = max(0, min(100, score + delta))
            if changed_score == score:
                continue
            changed = original.copy()
            changed.loc[:, feature] = changed_score
            label = str(model.predict(changed)[0])
            scores = model.predict_proba(changed)[0] if original_scores is not None else None
            changes.append({"feature": feature, "original_score": score, "perturbation": delta,
                            "resulting_score": changed_score, "predicted_career_profile": label,
                            "label_changed": label != original_label,
                            "class_scores": ({str(c): float(v) for c, v in zip(model.named_steps["classifier"].classes_, scores)}
                                             if scores is not None else None)})
    return {"original_prediction": original_label,
            "original_class_scores": ({str(c): float(v) for c, v in zip(model.named_steps["classifier"].classes_, original_scores)}
                                      if original_scores is not None else None),
            "perturbations": list(perturbations), "feature_changes": changes,
            "sensitive_features": sorted({item["feature"] for item in changes if item["label_changed"]}),
            "missing_features_not_perturbed": [feature for feature in features if profile.get(feature) is None],
            "limitations": "This is a local hypothetical model response, not a guaranteed learning outcome."}
