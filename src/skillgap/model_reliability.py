"""Evaluation-only probability reliability metrics on the untouched test split."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import matplotlib.pyplot as plt
import numpy as np
from sklearn.metrics import log_loss

from .model_persistence import load_model
from .training_data import DEFAULT_DATASET, load_training_data, split_training_data


def _ece(confidence: np.ndarray, correct: np.ndarray, bins: int) -> float:
    edges = np.linspace(0.0, 1.0, bins + 1)
    total = len(confidence)
    return float(sum((mask := (((confidence >= edges[i]) if i == 0 else (confidence > edges[i]))
                               & (confidence <= edges[i + 1]))).sum() / total
                     * abs(float(correct[mask].mean()) - float(confidence[mask].mean()))
                     for i in range(bins) if np.any(((confidence >= edges[i]) if i == 0 else (confidence > edges[i]))
                                                    & (confidence <= edges[i + 1]))))


def evaluate_reliability(*, model_dir: str = "models", dataset_path: str = str(DEFAULT_DATASET),
                         output_dir: str | Path | None = None, bins: int = 10) -> dict[str, Any]:
    if bins < 2:
        raise ValueError("bins must be at least 2")
    model, metadata = load_model(model_dir)
    if not callable(getattr(model, "predict_proba", None)):
        return {"probability_support": False, "status": "unavailable", "reason": "classifier has no predict_proba"}
    profiles, _ = load_training_data(dataset_path)
    parts = split_training_data(profiles, random_seed=int(metadata["random_seed"]))
    x_test, y_test = parts["X_test"], parts["y_test"]
    classes = [str(item) for item in model.named_steps["classifier"].classes_]
    probabilities = np.asarray(model.predict_proba(x_test), dtype=float)
    if probabilities.shape != (len(y_test), len(classes)) or not np.isfinite(probabilities).all():
        raise ValueError("model returned invalid probability dimensions or non-finite scores")
    if (probabilities < 0).any() or (probabilities > 1).any() or not np.allclose(probabilities.sum(axis=1), 1, atol=1e-6):
        raise ValueError("model predict_proba output must contain normalized probabilities")
    actual = np.asarray([classes.index(str(label)) for label in y_test])
    predicted = probabilities.argmax(axis=1)
    confidence = probabilities.max(axis=1)
    correct = (predicted == actual).astype(float)
    one_hot = np.eye(len(classes))[actual]
    per_class = {}
    for index, career in enumerate(classes):
        per_class[career] = {"expected_calibration_error": _ece(probabilities[:, index], one_hot[:, index], bins),
                             "brier_score": float(np.mean((probabilities[:, index] - one_hot[:, index]) ** 2)),
                             "mean_predicted_probability": float(probabilities[:, index].mean()),
                             "observed_frequency": float(one_hot[:, index].mean())}
    result = {"probability_support": True, "status": "evaluated (not calibrated)",
              "evaluation_partition": "untouched stratified Phase 4 test split; used for evaluation only",
              "test_rows": len(y_test), "classes": classes,
              "multiclass_brier_score_mean_sum": float(np.mean(np.sum((probabilities - one_hot) ** 2, axis=1))),
              "log_loss": float(log_loss(y_test, probabilities, labels=classes)),
              "top_label_expected_calibration_error": _ece(confidence, correct, bins),
              "score_margin_mean_top_minus_second": float(np.mean(np.sort(probabilities, axis=1)[:, -1]
                                                                    - np.sort(probabilities, axis=1)[:, -2])),
              "score_margin_median_top_minus_second": float(np.median(np.sort(probabilities, axis=1)[:, -1]
                                                                          - np.sort(probabilities, axis=1)[:, -2])),
              "per_class": per_class, "calibration_fitted": False,
              "limitations": "These are synthetic-data test metrics. Calibration on this dataset does not establish real-world reliability."}
    if output_dir is not None:
        directory = Path(output_dir)
        directory.mkdir(parents=True, exist_ok=True)
        fig, axis = plt.subplots(figsize=(7, 6))
        axis.plot([0, 1], [0, 1], "--", color="black", label="Ideal")
        for index, career in enumerate(classes):
            edges = np.linspace(0, 1, bins + 1)
            means, rates = [], []
            for i in range(bins):
                lower = probabilities[:, index] >= edges[i] if i == 0 else probabilities[:, index] > edges[i]
                mask = lower & (probabilities[:, index] <= edges[i + 1])
                if mask.any():
                    means.append(float(probabilities[mask, index].mean()))
                    rates.append(float(one_hot[mask, index].mean()))
            axis.plot(means, rates, marker="o", label=career)
        axis.set(xlim=(0, 1), ylim=(0, 1), xlabel="Mean predicted class probability",
                 ylabel="Observed class frequency", title="Class-wise reliability (synthetic test split)")
        axis.grid(alpha=0.2); axis.legend(fontsize=8)
        path = directory / "reliability_diagram.png"
        fig.savefig(path, dpi=140, bbox_inches="tight"); plt.close(fig)
        result["plot"] = str(path)
    return result
