"""Leakage-safe, reproducible permutation importance on an internal validation split."""

from __future__ import annotations

from typing import Any

import numpy as np
import pandas as pd
from sklearn.base import clone
from sklearn.inspection import permutation_importance as sklearn_permutation_importance
from sklearn.metrics import f1_score
from sklearn.model_selection import train_test_split

from .data_validation import SKILLS
from .model_persistence import load_model
from .training_data import DEFAULT_DATASET, load_training_data, split_training_data


def run_permutation_importance(*, model_dir: str = "models", dataset_path: str = str(DEFAULT_DATASET),
                               seed: int = 42, repeats: int = 10) -> dict[str, Any]:
    if repeats < 2:
        raise ValueError("repeats must be at least 2")
    model, metadata = load_model(model_dir)
    profiles, _ = load_training_data(dataset_path)
    split = split_training_data(profiles, random_seed=int(metadata["random_seed"]))
    x_fit, x_val, y_fit, y_val = train_test_split(
        split["X_train"], split["y_train"], test_size=0.25,
        random_state=seed, stratify=split["y_train"],
    )
    estimator = clone(model).fit(x_fit, y_fit)
    baseline = float(f1_score(y_val, estimator.predict(x_val), average="macro", zero_division=0))
    result = sklearn_permutation_importance(estimator, x_val, y_val, scoring="f1_macro",
                                            n_repeats=repeats, random_state=seed)
    manual = manual_permutation_importance(estimator, x_val, y_val, repeats=repeats, seed=seed)
    ranked = [{"feature": name, "mean_importance": float(mean), "std_importance": float(std), "rank": rank + 1}
              for rank, (name, mean, std) in enumerate(sorted(zip(SKILLS, result.importances_mean,
                                                                   result.importances_std), key=lambda row: (-row[1], row[0])))]
    return {"method": "scikit-learn permutation_importance", "scoring": "macro F1",
            "baseline_validation_macro_f1": baseline, "repeats": repeats, "random_seed": seed,
            "validation_rows": len(y_val), "training_rows_for_interpretation": len(y_fit),
            "held_out_test_used": False, "items": ranked, "manual_verification": manual,
            "limitations": "Correlated features can share importance; negative values can occur from sampling variation.",
            "model_name": metadata["model_name"]}


def manual_permutation_importance(estimator: Any, x: pd.DataFrame, y: pd.Series, *,
                                  repeats: int = 5, seed: int = 42) -> dict[str, Any]:
    """Educational equivalent: baseline macro F1 minus shuffled-feature macro F1."""
    if repeats < 1:
        raise ValueError("repeats must be positive")
    baseline = float(f1_score(y, estimator.predict(x), average="macro", zero_division=0))
    rng = np.random.default_rng(seed)
    scores: dict[str, list[float]] = {}
    for feature in x.columns:
        values = []
        for _ in range(repeats):
            changed = x.copy()
            changed.loc[:, feature] = rng.permutation(changed[feature].to_numpy())
            values.append(baseline - float(f1_score(y, estimator.predict(changed), average="macro", zero_division=0)))
        scores[str(feature)] = values
    return {"baseline_macro_f1": baseline,
            "items": [{"feature": name, "mean_importance": float(np.mean(vals)),
                       "std_importance": float(np.std(vals, ddof=1)) if len(vals) > 1 else 0.0}
                      for name, vals in scores.items()]}
