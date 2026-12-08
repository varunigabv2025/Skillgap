"""Visualization helpers for generated Phase 8 interpretation outputs."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import matplotlib.pyplot as plt


def plot_importance(items: list[dict[str, Any]], path: str | Path, *, value_key: str = "importance",
                    title: str = "Global feature importance") -> str:
    ordered = list(reversed(items))
    fig, axis = plt.subplots(figsize=(9, max(4, len(ordered) * 0.36)))
    axis.barh([item["feature"] for item in ordered], [item[value_key] for item in ordered], color="#2364aa")
    axis.set(title=title, xlabel=value_key.replace("_", " ").title())
    axis.grid(axis="x", alpha=0.2); fig.tight_layout()
    target = Path(path); target.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(target, dpi=140, bbox_inches="tight"); plt.close(fig)
    return str(target)
