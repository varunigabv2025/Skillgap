"""Optional SHAP adapter with an explicit model-agnostic fallback."""

from __future__ import annotations

from typing import Any

import numpy as np
import pandas as pd
import matplotlib.pyplot as plt
from pathlib import Path


def explain_with_shap(model: Any, background: pd.DataFrame, profiles: pd.DataFrame,
                      class_names: list[str], *, max_background: int = 25,
                      output_dir: str | Path | None = None) -> dict[str, Any]:
    try:
        import shap
    except Exception as exc:
        return {"available": False, "method": "leave-one-feature reference contrast fallback",
                "status": "SHAP unavailable", "reason": str(exc)}
    bounded = background.sample(min(max_background, len(background)), random_state=42)
    try:
        explainer = shap.Explainer(model.predict_proba, bounded, algorithm="permutation",
                                   feature_names=list(profiles.columns))
        explanation = explainer(profiles, max_evals=2 * len(profiles.columns) + 1)
        values = np.asarray(explanation.values)
        if values.ndim != 3 or values.shape[:2] != (len(profiles), len(profiles.columns)):
            raise ValueError(f"unexpected SHAP output shape {values.shape}")
        if values.shape[2] != len(class_names):
            raise ValueError("SHAP class output does not match classifier classes")
        base = np.asarray(explanation.base_values)
        prediction = np.asarray(model.predict_proba(profiles))
        if base.shape != prediction.shape:
            raise ValueError(f"unexpected SHAP base-value shape {base.shape}")
        additive_error = float(np.max(np.abs(values.sum(axis=1) + base - prediction)))
        per_row = []
        for row in range(len(profiles)):
            by_class = {}
            for class_index, career in enumerate(class_names):
                items = [{"feature": str(profiles.columns[feature_index]),
                          "contribution": float(values[row, feature_index, class_index])}
                         for feature_index in range(len(profiles.columns))]
                by_class[career] = {
                    "items": items,
                    "positive_contributions": [item for item in items if item["contribution"] > 0],
                    "negative_contributions": [item for item in items if item["contribution"] < 0],
                }
            per_row.append(by_class)
        global_values = np.mean(np.abs(values), axis=(0, 2))
        plot_files = []
        if output_dir is not None:
            directory = Path(output_dir)
            directory.mkdir(parents=True, exist_ok=True)
            mean_importance = np.argsort(global_values)
            fig, axis = plt.subplots(figsize=(8, 5))
            axis.barh([profiles.columns[i] for i in mean_importance], global_values[mean_importance], color="#4c78a8")
            axis.set(xlabel="Mean absolute SHAP value (probability scale)", title="SHAP global importance")
            fig.tight_layout()
            summary_path = directory / "shap_summary.png"
            fig.savefig(summary_path, dpi=140, bbox_inches="tight"); plt.close(fig)
            plot_files.append(str(summary_path))
            for row in range(min(3, len(profiles))):
                predicted_class = int(np.argmax(prediction[row]))
                contributions = values[row, :, predicted_class]
                order = np.argsort(np.abs(contributions))
                current = float(base[row, predicted_class])
                fig, axis = plt.subplots(figsize=(8, 5))
                labels = [str(profiles.columns[i]) for i in order]
                for position, feature_index in enumerate(order):
                    value = float(contributions[feature_index])
                    axis.barh(position, value, left=current,
                              color="#2a9d8f" if value >= 0 else "#e76f51")
                    current += value
                axis.set_yticks(range(len(labels)), labels)
                axis.axvline(float(base[row, predicted_class]), color="#777777", linestyle="--", linewidth=0.8)
                axis.axvline(float(prediction[row, predicted_class]), color="#222222", linestyle=":", linewidth=0.9)
                axis.set(xlabel="Cumulative contribution to predicted probability",
                         title=f"SHAP waterfall: {class_names[predicted_class]}")
                fig.tight_layout()
                local_path = directory / f"shap_waterfall_{row + 1}.png"
                fig.savefig(local_path, dpi=140, bbox_inches="tight"); plt.close(fig)
                plot_files.append(str(local_path))
        return {"available": True, "method": "SHAP PermutationExplainer",
                "explained_output": "predict_proba probability", "background_rows": len(bounded),
                "global_importance": [{"feature": str(profiles.columns[i]), "mean_absolute_shap": float(value)}
                                       for i, value in enumerate(global_values)],
                "local_values": per_row, "max_additivity_error": additive_error,
                "additivity_verified": additive_error < 1e-5, "plots": plot_files, "status": "executed"}
    except Exception as exc:
        return {"available": False, "method": "leave-one-feature reference contrast fallback",
                "status": "SHAP execution failed", "reason": f"{type(exc).__name__}: {exc}"}
