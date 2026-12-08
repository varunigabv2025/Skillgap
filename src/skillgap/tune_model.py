"""Bounded, training-partition-only classifier search with stratified CV."""

from __future__ import annotations

from typing import Any

import numpy as np
import pandas as pd
from sklearn.model_selection import GridSearchCV, StratifiedKFold

from .model_registry import MODEL_NAMES, MODEL_SEARCH_SPACES, RANDOM_SEED, build_classifier

CV_FOLDS = 5


def tune_models(X_train: pd.DataFrame, y_train: pd.Series, *, random_seed: int = RANDOM_SEED,
                cv_folds: int = CV_FOLDS) -> dict[str, dict[str, Any]]:
    """Tune each non-baseline classifier; the test split is never accepted here."""
    if cv_folds < 2 or y_train.value_counts().min() < cv_folds:
        raise ValueError("each training class must contain at least cv_folds rows")
    cv = StratifiedKFold(n_splits=cv_folds, shuffle=True, random_state=random_seed)
    result: dict[str, dict[str, Any]] = {}
    for name in MODEL_NAMES:
        if name == "dummy":
            continue
        search = GridSearchCV(
            build_classifier(name, random_seed=random_seed), MODEL_SEARCH_SPACES[name],
            scoring="f1_macro", cv=cv, n_jobs=1, refit=True, return_train_score=False,
            error_score="raise",
        )
        search.fit(X_train, y_train)
        cv_rows = []
        for index, params in enumerate(search.cv_results_["params"]):
            cv_rows.append({
                "params": params,
                "mean_macro_f1": float(search.cv_results_["mean_test_score"][index]),
                "std_macro_f1": float(search.cv_results_["std_test_score"][index]),
                "rank": int(search.cv_results_["rank_test_score"][index]),
            })
        result[name] = {
            "best_params": search.best_params_,
            "best_macro_f1": float(search.best_score_),
            "best_std_macro_f1": float(search.cv_results_["std_test_score"][search.best_index_]),
            "candidates": cv_rows,
            "best_estimator": search.best_estimator_,
        }
    return result
