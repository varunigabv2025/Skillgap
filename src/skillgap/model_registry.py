"""Reproducible classifier configurations wrapped in train-fitted pipelines."""

from __future__ import annotations

from typing import Any

from sklearn.dummy import DummyClassifier
from sklearn.ensemble import GradientBoostingClassifier, RandomForestClassifier
from sklearn.neighbors import KNeighborsClassifier
from sklearn.linear_model import LogisticRegression
from sklearn.svm import SVC
from sklearn.tree import DecisionTreeClassifier
from sklearn.pipeline import Pipeline

from .transformations import build_feature_pipeline

RANDOM_SEED = 42
MODEL_NAMES = (
    "dummy", "knn", "logistic_regression", "decision_tree",
    "random_forest", "svc", "gradient_boosting",
)
MODEL_SEARCH_SPACES: dict[str, dict[str, list[Any]]] = {
    "knn": {"classifier__n_neighbors": [3, 5], "classifier__weights": ["uniform", "distance"], "classifier__metric": ["euclidean", "manhattan"]},
    "logistic_regression": {"classifier__C": [0.1, 1.0, 10.0]},
    "decision_tree": {"classifier__max_depth": [None, 8], "classifier__min_samples_split": [2, 5], "classifier__min_samples_leaf": [1, 2], "classifier__criterion": ["gini", "entropy"]},
    "random_forest": {"classifier__n_estimators": [50, 100], "classifier__max_depth": [None, 10], "classifier__min_samples_leaf": [1, 2], "classifier__max_features": ["sqrt", None]},
    "svc": {"classifier__C": [0.5, 1.0, 2.0], "classifier__kernel": ["linear", "rbf"], "classifier__gamma": ["scale", "auto"]},
    "gradient_boosting": {"classifier__n_estimators": [50, 100], "classifier__learning_rate": [0.05, 0.1], "classifier__max_depth": [2, 3]},
}


def build_classifier(model_name: str, *, random_seed: int = RANDOM_SEED) -> Pipeline:
    """Construct an unfitted preprocessing/classifier pipeline."""
    if model_name not in MODEL_NAMES:
        raise ValueError(f"unknown model '{model_name}'; choose from {', '.join(MODEL_NAMES)}")
    estimators = {
        "dummy": DummyClassifier(strategy="most_frequent"),
        "knn": KNeighborsClassifier(n_neighbors=5, weights="uniform", metric="euclidean"),
        "logistic_regression": LogisticRegression(C=1.0, max_iter=1000, random_state=random_seed),
        "decision_tree": DecisionTreeClassifier(random_state=random_seed),
        "random_forest": RandomForestClassifier(n_estimators=100, max_features="sqrt", random_state=random_seed, n_jobs=1),
        "svc": SVC(C=1.0, kernel="rbf", gamma="scale", probability=True, random_state=random_seed),
        "gradient_boosting": GradientBoostingClassifier(n_estimators=100, learning_rate=0.1, max_depth=3, random_state=random_seed),
    }
    scale = "standard" if model_name in {"knn", "logistic_regression", "svc"} else "none"
    return Pipeline([
        ("features", build_feature_pipeline(scaler=scale)),
        ("classifier", estimators[model_name]),
    ])
