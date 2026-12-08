"""Bounded PDP/ICE response plots; these are hypothetical, non-causal responses."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd


def plot_feature_response(model: Any, background: pd.DataFrame, features: list[str], output_dir: str | Path,
                         *, sample_size: int = 40) -> list[str]:
    if not features:
        return []
    target = Path(output_dir)
    target.mkdir(parents=True, exist_ok=True)
    sample = background.sample(min(sample_size, len(background)), random_state=42).copy()
    classes = [str(item) for item in model.named_steps["classifier"].classes_]
    written = []
    fig, axes = plt.subplots(len(features), 1, figsize=(9, 3.4 * len(features)), squeeze=False)
    for axis, feature in zip(axes[:, 0], features):
        grid = np.linspace(0, 100, 21)
        values = np.zeros((len(grid), len(classes)))
        ice = np.zeros((len(sample), len(grid)))
        base_class = int(np.argmax(model.predict_proba(sample).mean(axis=0)))
        for gi, value in enumerate(grid):
            hypothetical = sample.copy()
            hypothetical.loc[:, feature] = value
            probabilities = model.predict_proba(hypothetical)
            values[gi] = probabilities.mean(axis=0)
            ice[:, gi] = probabilities[:, base_class]
        axis2 = axis.twinx()
        for row in ice[:min(len(ice), 12)]:
            axis2.plot(grid, row, color="#adb5bd", alpha=0.25, linewidth=0.7)
        for class_index, career in enumerate(classes):
            axis.plot(grid, values[:, class_index], label=f"P({career})", linewidth=1.8)
        axis.set(xlim=(0, 100), xlabel=f"Hypothetical {feature} score", ylabel="Mean predicted probability",
                 title=f"Partial dependence and ICE: {feature}")
        axis.grid(alpha=0.2)
        axis.legend(fontsize=7, ncol=2)
        axis2.set_ylabel(f"ICE probability for {classes[base_class]}")
    fig.suptitle("Model feature response (not a causal effect)")
    fig.tight_layout()
    path = target / "feature_response_pdp_ice.png"
    fig.savefig(path, dpi=140, bbox_inches="tight")
    plt.close(fig)
    written.append(str(path))
    if len(features) >= 2:
        f1, f2 = features[:2]
        grid = np.linspace(0, 100, 15)
        response = np.zeros((len(grid), len(grid)))
        baseline = sample.median(axis=0)
        class_index = int(np.argmax(model.predict_proba(pd.DataFrame([baseline], columns=sample.columns))[0]))
        for i, first in enumerate(grid):
            rows = pd.DataFrame([baseline] * len(grid), columns=sample.columns)
            rows.loc[:, f1] = first
            rows.loc[:, f2] = grid
            response[i] = model.predict_proba(rows)[:, class_index]
        fig, axis = plt.subplots(figsize=(7, 5))
        mesh = axis.pcolormesh(grid, grid, response, shading="auto", cmap="viridis", vmin=0, vmax=1)
        fig.colorbar(mesh, ax=axis, label=f"P({classes[class_index]})")
        axis.set(xlabel=f"Hypothetical {f1} score", ylabel=f"Hypothetical {f2} score",
                 title="Two-feature response surface (other features at median)")
        path = target / "feature_response_interaction.png"
        fig.savefig(path, dpi=140, bbox_inches="tight")
        plt.close(fig)
        written.append(str(path))
    return written
