"""Deterministic bounded counterfactual search over hypothetical skill scores."""

from __future__ import annotations

from itertools import combinations, product
from typing import Any

import pandas as pd


def search_counterfactual(model: Any, profile: dict[str, float | None], target_career: str, *,
                          max_changed_features: int = 2, step: int = 10,
                          max_candidates: int = 5000, score_min: int = 0,
                          score_max: int = 100) -> dict[str, Any]:
    classes = [str(item) for item in model.named_steps["classifier"].classes_]
    if target_career not in classes:
        raise ValueError(f"target_career must be one of: {', '.join(classes)}")
    if max_changed_features not in (1, 2) or step < 1 or max_candidates < 1 or not 0 <= score_min <= score_max <= 100:
        raise ValueError("max_changed_features must be 1 or 2, step/max_candidates positive, and bounds within [0, 100]")
    features = list(model.feature_names_in_)
    original = {key: profile.get(key) for key in features}
    invalid = [key for key, value in original.items() if value is not None and
               (isinstance(value, bool) or not isinstance(value, (int, float)) or not 0 <= value <= 100)]
    if invalid:
        raise ValueError(f"skill values must be between 0 and 100 or null: {', '.join(invalid)}")
    original_frame = pd.DataFrame([original])
    original_prediction = str(model.predict(original_frame)[0])
    scores = model.predict_proba(original_frame)[0]
    base = {str(label): float(score) for label, score in zip(classes, scores)}
    adjustable = [feature for feature in features if original[feature] is not None]
    candidates: list[dict[str, Any]] = []
    count = 0
    for size in range(1, min(max_changed_features, len(adjustable)) + 1):
        for selected in combinations(adjustable, size):
            grids = []
            for feature in selected:
                current = float(original[feature])
                vals = [float(value) for value in range(score_min, score_max + 1, step) if abs(value - current) > 1e-9]
                vals.extend([float(score_min), float(score_max)])
                grids.append(sorted(set(vals)))
            for values in product(*grids):
                if count >= max_candidates:
                    break
                count += 1
                candidate = dict(original)
                for feature, value in zip(selected, values):
                    candidate[feature] = value
                frame = pd.DataFrame([candidate])
                prediction = str(model.predict(frame)[0])
                if prediction == target_career:
                    distance = sum(abs(float(candidate[f]) - float(original[f])) for f in selected)
                    scores_after = model.predict_proba(frame)[0]
                    candidates.append({"modified_profile": candidate,
                                       "changed_features": [{"feature": f, "from": original[f], "to": candidate[f]}
                                                            for f in selected],
                                       "total_absolute_score_change": float(distance),
                                       "predicted_career_profile": prediction,
                                       "class_scores": {str(c): float(s) for c, s in zip(classes, scores_after)}})
            if count >= max_candidates:
                break
        if count >= max_candidates:
            break
    candidates.sort(key=lambda item: (item["total_absolute_score_change"], len(item["changed_features"])))
    return {"status": "found" if candidates else "no_result", "target_career": target_career,
            "original_prediction": original_prediction, "original_class_scores": base,
            "candidate": candidates[0] if candidates else None, "evaluated_candidates": count,
            "search_constraints": {"max_changed_features": max_changed_features, "step": step,
                                   "max_candidates": max_candidates, "score_min": score_min, "score_max": score_max},
            "missing_features_held_fixed": [key for key, value in original.items() if value is None],
            "limitations": "Bounded grid search is not globally optimal. Changed self-reported scores do not guarantee proficiency or outcomes."}
