"""Transparent input-completeness, score-margin and familiarity indicators."""

from __future__ import annotations

import math
from numbers import Real
from typing import Any

import numpy as np
import pandas as pd
from sklearn.neighbors import NearestNeighbors


def assess_prediction(model: Any, profile: dict[str, Any], training_profiles: pd.DataFrame, *,
                      margin_threshold: float = 0.10, unfamiliar_percentile: float = 95.0,
                      sensitivity_features: list[str] | None = None) -> dict[str, Any]:
    features = list(model.feature_names_in_)
    if not 0 <= margin_threshold <= 1 or not 0 <= unfamiliar_percentile <= 100:
        raise ValueError("margin_threshold must be in [0, 1] and unfamiliar_percentile in [0, 100]")
    invalid = {name: profile.get(name) for name in features
               if profile.get(name) is not None and
               (isinstance(profile[name], bool) or not isinstance(profile[name], Real)
                or not math.isfinite(float(profile[name])) or not 0 <= profile[name] <= 100)}
    if invalid:
        return {"status": "invalid_input", "invalid_values": invalid}
    missing = [name for name in features if profile.get(name) is None]
    completeness = (len(features) - len(missing)) / len(features)
    if len(features) - len(missing) < 3:
        return {"status": "insufficient_information", "observed_features": len(features) - len(missing),
                "required_observed_features": 3, "missing_features": missing, "assessment_completeness": completeness}
    row = pd.DataFrame([{name: profile.get(name) for name in features}], columns=features)
    scores = np.asarray(model.predict_proba(row)[0]) if callable(getattr(model, "predict_proba", None)) else None
    margin = float(np.sort(scores)[-1] - np.sort(scores)[-2]) if scores is not None else None
    numeric = training_profiles.loc[:, features].fillna(training_profiles.loc[:, features].median())
    reference = numeric.sample(min(250, len(numeric)), random_state=42)
    medians = numeric.median()
    scales = numeric.std().replace(0, 1)
    normalized = (reference - medians) / scales
    nearest = NearestNeighbors(n_neighbors=min(2, len(normalized))).fit(normalized)
    distances = nearest.kneighbors(normalized, return_distance=True)[0]
    # Include self-distance only when sample size is one; normal dataset has >1 row.
    reference_distances = distances[:, 1] if distances.shape[1] > 1 else distances[:, 0]
    threshold = float(np.percentile(reference_distances, unfamiliar_percentile))
    filled = row.fillna(medians)
    query = (filled - medians) / scales
    distance = float(nearest.kneighbors(query, n_neighbors=1, return_distance=True)[0][0, 0])
    return {"status": "assessed", "assessment_completeness": float(completeness), "missing_features": missing,
            "leading_score_margin": margin, "small_leading_score_margin": margin is not None and margin < margin_threshold,
            "margin_threshold": margin_threshold, "prediction_sensitivity_features": sensitivity_features or [],
            "potentially_unfamiliar_combination": distance > threshold,
            "nearest_training_profile_distance": distance, "unfamiliar_distance_threshold": threshold,
            "unfamiliar_percentile": unfamiliar_percentile,
            "invalid_input_values": [],
            "limitations": "Heuristic indicators, not statistically validated uncertainty estimates; missing values are median-imputed by the fitted model."}
