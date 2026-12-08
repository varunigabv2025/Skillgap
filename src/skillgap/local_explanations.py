"""Local model explanations that separate model behaviour from skill gaps."""

from __future__ import annotations

from typing import Any

import numpy as np
import pandas as pd


def explain_profile(model: Any, profile: dict[str, float | None], reference: pd.DataFrame,
                    career_labels: list[str]) -> dict[str, Any]:
    row = pd.DataFrame([{key: value for key, value in profile.items() if key in reference.columns}],
                       columns=reference.columns).astype(float)
    predicted = str(model.predict(row)[0])
    scores = model.predict_proba(row)[0] if callable(getattr(model, "predict_proba", None)) else None
    class_names = [str(item) for item in model.named_steps["classifier"].classes_]
    if career_labels and set(class_names) != set(career_labels):
        raise ValueError("provided career labels do not match the fitted classifier classes")
    contributions = []
    if scores is not None:
        predicted_index = class_names.index(predicted)
        baseline = reference.median(axis=0).to_dict()
        for feature in reference.columns:
            if pd.isna(row.iloc[0][feature]):
                continue
            changed = row.copy()
            changed.loc[:, feature] = baseline[feature]
            delta = float(model.predict_proba(row)[0, predicted_index] - model.predict_proba(changed)[0, predicted_index])
            contributions.append({"feature": str(feature), "score_contrast": delta,
                                  "direction": "supports" if delta > 0 else "opposes" if delta < 0 else "neutral"})
    contributions.sort(key=lambda item: (-abs(item["score_contrast"]), item["feature"]))
    return {"predicted_synthetic_career_profile": predicted,
            "alternative_class_scores": ({str(label): float(score) for label, score in zip(class_names, scores)}
                                         if scores is not None else None),
            "explanation_method": "leave-one-feature median-reference probability contrast",
            "most_influential_features": contributions[:5],
            "positive_contributions": [item for item in contributions if item["score_contrast"] > 0],
            "negative_contributions": [item for item in contributions if item["score_contrast"] < 0],
            "missing_or_imputed_features": [key for key in reference.columns if profile.get(key) is None],
            "limitations": "Reference contrasts are not additive attributions or causal effects; the median reference can be unrealistic.",
            "synthetic_data": True}
