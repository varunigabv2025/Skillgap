"""Cross-validation and held-out evaluation reports and visualizations."""

from __future__ import annotations

import json
import time
from pathlib import Path
from typing import Any

import matplotlib

matplotlib.use("Agg", force=True)
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
import seaborn as sns
from sklearn.metrics import (
    accuracy_score, classification_report, confusion_matrix, f1_score,
    make_scorer, precision_score, recall_score,
)
from sklearn.model_selection import StratifiedKFold, cross_validate, learning_curve

from .data_validation import CAREERS
from .model_registry import MODEL_NAMES, RANDOM_SEED, build_classifier

SCORING = {
    "accuracy": "accuracy",
    "macro_precision": make_scorer(precision_score, average="macro", zero_division=0),
    "macro_recall": make_scorer(recall_score, average="macro", zero_division=0),
    "macro_f1": make_scorer(f1_score, average="macro", zero_division=0),
    "weighted_f1": make_scorer(f1_score, average="weighted", zero_division=0),
}
PLOT_NAMES = (
    "01_cv_accuracy_comparison.png", "02_cv_macro_f1_comparison.png",
    "03_training_time_comparison.png", "04_selected_confusion_matrix.png",
    "05_per_class_metrics.png", "06_selected_learning_curve.png",
    "07_hyperparameter_search_results.png",
)


def evaluate_candidates(X_train: pd.DataFrame, y_train: pd.Series, *, random_seed: int = RANDOM_SEED,
                        cv_folds: int = 5) -> dict[str, dict[str, Any]]:
    """Evaluate default candidates with identical stratified folds, only on training data."""
    if y_train.value_counts().min() < cv_folds:
        raise ValueError("each training class must contain at least cv_folds rows")
    cv = StratifiedKFold(n_splits=cv_folds, shuffle=True, random_state=random_seed)
    records: dict[str, dict[str, Any]] = {}
    for name in MODEL_NAMES:
        started = time.perf_counter()
        scores = cross_validate(
            build_classifier(name, random_seed=random_seed), X_train, y_train,
            cv=cv, scoring=SCORING, return_train_score=False, n_jobs=1, error_score="raise",
        )
        records[name] = {
            "accuracy_mean": float(np.mean(scores["test_accuracy"])),
            "accuracy_std": float(np.std(scores["test_accuracy"], ddof=1)),
            "macro_precision_mean": float(np.mean(scores["test_macro_precision"])),
            "macro_recall_mean": float(np.mean(scores["test_macro_recall"])),
            "macro_f1_mean": float(np.mean(scores["test_macro_f1"])),
            "macro_f1_std": float(np.std(scores["test_macro_f1"], ddof=1)),
            "weighted_f1_mean": float(np.mean(scores["test_weighted_f1"])),
            "training_time_seconds": float(np.mean(scores["fit_time"])),
            "elapsed_seconds": float(time.perf_counter() - started),
        }
    return records


def evaluate_test(model: Any, X_test: pd.DataFrame, y_test: pd.Series) -> dict[str, Any]:
    """Compute held-out metrics and class-level reports once after model selection."""
    predictions = model.predict(X_test)
    labels = list(CAREERS)
    return {
        "accuracy": float(accuracy_score(y_test, predictions)),
        "macro_precision": float(precision_score(y_test, predictions, labels=labels, average="macro", zero_division=0)),
        "macro_recall": float(recall_score(y_test, predictions, labels=labels, average="macro", zero_division=0)),
        "macro_f1": float(f1_score(y_test, predictions, labels=labels, average="macro", zero_division=0)),
        "weighted_f1": float(f1_score(y_test, predictions, labels=labels, average="weighted", zero_division=0)),
        "per_class": classification_report(y_test, predictions, labels=labels, output_dict=True, zero_division=0),
        "classification_report": classification_report(y_test, predictions, labels=labels, zero_division=0),
        "confusion_matrix": confusion_matrix(y_test, predictions, labels=labels).tolist(),
        "career_labels": labels,
    }


def _jsonable(value: Any) -> Any:
    if isinstance(value, dict):
        return {str(k): _jsonable(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [_jsonable(v) for v in value]
    if isinstance(value, (np.integer,)): return int(value)
    if isinstance(value, (np.floating,)): return float(value)
    if isinstance(value, np.ndarray): return value.tolist()
    return value


def write_evaluation_reports(
    output_dir: str | Path, candidate_metrics: dict[str, dict[str, Any]],
    tuning_results: dict[str, dict[str, Any]], selected_name: str, selected_model: Any,
    X_train: pd.DataFrame, y_train: pd.Series, X_test: pd.DataFrame, y_test: pd.Series,
    *, random_seed: int = RANDOM_SEED,
) -> dict[str, Any]:
    """Write actual CV/test metrics, CSV, and seven headless plots."""
    output = Path(output_dir); output.mkdir(parents=True, exist_ok=True)
    test_metrics = evaluate_test(selected_model, X_test, y_test)
    report = {
        "primary_selection_metric": "macro_f1",
        "selected_model": selected_name,
        "candidate_cross_validation": candidate_metrics,
        "tuning_results": {
            name: {k: v for k, v in details.items() if k != "best_estimator"}
            for name, details in tuning_results.items()
        },
        "final_test": test_metrics,
        "plots": list(PLOT_NAMES),
    }
    (output / "model_metrics.json").write_text(json.dumps(_jsonable(report), indent=2, allow_nan=False) + "\n", encoding="utf-8")
    rows = []
    for name, vals in candidate_metrics.items():
        tuned = tuning_results.get(name, {})
        rows.append({"model": name, **vals, "tuned_macro_f1_mean": tuned.get("best_macro_f1"), "tuned_macro_f1_std": tuned.get("best_std_macro_f1")})
    pd.DataFrame(rows).to_csv(output / "cross_validation_comparison.csv", index=False)
    sns.set_theme(style="whitegrid")
    frame = pd.DataFrame(rows)

    def save(filename: str) -> None:
        plt.tight_layout(); plt.savefig(output / filename, dpi=140, bbox_inches="tight"); plt.close()

    for col, title, filename in (("accuracy_mean", "Cross-validation accuracy", PLOT_NAMES[0]),
                                 ("macro_f1_mean", "Cross-validation macro F1", PLOT_NAMES[1]),
                                 ("training_time_seconds", "Mean candidate training time per fold", PLOT_NAMES[2])):
        plt.figure(figsize=(10, 5)); ax = sns.barplot(data=frame, x="model", y=col, color="steelblue"); ax.set_title(title); ax.tick_params(axis="x", rotation=25); save(filename)
    matrix = np.asarray(test_metrics["confusion_matrix"])
    plt.figure(figsize=(7, 6)); sns.heatmap(matrix, annot=True, fmt="d", cmap="Blues", xticklabels=CAREERS, yticklabels=CAREERS); plt.xlabel("Predicted career label"); plt.ylabel("Generated career label"); plt.xticks(rotation=30, ha="right"); plt.yticks(rotation=0); plt.title(f"Held-out confusion matrix: {selected_name}"); save(PLOT_NAMES[3])
    per = test_metrics["per_class"]
    class_frame = pd.DataFrame([{"career": label, "precision": per[label]["precision"], "recall": per[label]["recall"], "f1": per[label]["f1-score"]} for label in CAREERS]).melt(id_vars="career", var_name="metric", value_name="score")
    plt.figure(figsize=(10, 5)); sns.barplot(data=class_frame, x="career", y="score", hue="metric"); plt.xticks(rotation=25, ha="right"); plt.ylim(0, 1); plt.title("Held-out per-class metrics"); save(PLOT_NAMES[4])
    sizes, train_scores, valid_scores = learning_curve(
        selected_model, X_train, y_train,
        cv=StratifiedKFold(n_splits=3, shuffle=True, random_state=random_seed),
        scoring="f1_macro", train_sizes=np.linspace(.3, 1.0, 4), n_jobs=1,
    )
    plt.figure(figsize=(8, 5)); plt.plot(sizes, train_scores.mean(axis=1), marker="o", label="Training folds"); plt.plot(sizes, valid_scores.mean(axis=1), marker="o", label="Validation folds"); plt.xlabel("Training rows per fold"); plt.ylabel("Macro F1"); plt.ylim(0, 1.02); plt.title(f"Learning curve: {selected_name}"); plt.legend(); save(PLOT_NAMES[5])
    search_rows = [{"model": name, "candidate": index, "mean_macro_f1": entry["mean_macro_f1"]} for name, details in tuning_results.items() for index, entry in enumerate(details["candidates"])]
    plt.figure(figsize=(11, 5))
    if search_rows:
        sns.stripplot(data=pd.DataFrame(search_rows), x="model", y="mean_macro_f1", jitter=.25, size=5)
        plt.xticks(rotation=25, ha="right"); plt.ylabel("Training CV macro F1")
    else:
        plt.axis("off"); plt.text(.5, .5, "No hyperparameter search supplied", ha="center", va="center")
    plt.title("Bounded hyperparameter search candidates"); save(PLOT_NAMES[6])
    return report
