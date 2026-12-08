"""Headless charts for recommendation ranks, score components, and evaluation."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import matplotlib

matplotlib.use("Agg")

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
import seaborn as sns


def generate_recommendation_visualizations(
    resource_batches: list[dict[str, Any]], project_batches: list[dict[str, Any]],
    metrics: dict[str, Any], output_dir: str | Path,
) -> list[Path]:
    directory = Path(output_dir); directory.mkdir(parents=True, exist_ok=True)
    outputs: list[Path] = []
    sns.set_theme(style="whitegrid")

    def save(fig: plt.Figure, filename: str) -> None:
        path = directory / filename
        fig.tight_layout(); fig.savefig(path, dpi=140, bbox_inches="tight"); plt.close(fig); outputs.append(path)

    def ranking_chart(batch: list[dict[str, Any]], title: str, filename: str) -> None:
        selected = next((item for item in batch if item["recommendations"]), batch[0] if batch else None)
        records = selected["recommendations"][:5] if selected else []
        fig, ax = plt.subplots(figsize=(9, 4.5))
        if records:
            frame = pd.DataFrame(records)
            sns.barplot(data=frame, x="ranking_score", y="title", hue="difficulty", dodge=False, ax=ax)
            ax.set_xlim(0, 1); ax.set_xlabel("Deterministic ranking score (not a probability)")
        else:
            ax.text(.5, .5, "No eligible recommendations", ha="center", va="center", transform=ax.transAxes)
            ax.set_axis_off()
        ax.set_title(title); save(fig, filename)

    ranking_chart(resource_batches, "Top learning resources", "01_resource_ranking.png")
    ranking_chart(project_batches, "Top practical projects", "02_project_ranking.png")

    first_resources = next((item["recommendations"] for item in resource_batches if item["recommendations"]), [])
    first_projects = next((item["recommendations"] for item in project_batches if item["recommendations"]), [])
    recommendations = first_resources + first_projects
    component_rows = []
    for item in recommendations[:10]:
        for name, value in item["score_components"].items():
            if value is not None:
                component_rows.append({"title": item["title"][:34], "component": name.replace("_", " "), "score": value})
    fig, ax = plt.subplots(figsize=(10, 5))
    if component_rows:
        sns.barplot(data=pd.DataFrame(component_rows), x="title", y="score", hue="component", ax=ax)
        ax.set_ylim(0, 1); ax.tick_params(axis="x", rotation=35)
    else:
        ax.text(.5, .5, "No score components available", ha="center", va="center", transform=ax.transAxes)
    ax.set_title("Recommendation score component comparison"); save(fig, "03_score_components.png")

    gap_rows = []
    for batch in project_batches:
        for item in batch["recommendations"]:
            for skill in item["practice_skills"]:
                gap_rows.append({"profile_career": f"{batch['profile_id']}\n{batch['target_career']}", "skill": skill, "covered": 1})
    fig, ax = plt.subplots(figsize=(11, max(4, min(12, len(gap_rows) * .15))))
    if gap_rows:
        table = pd.DataFrame(gap_rows).groupby(["profile_career", "skill"], sort=False)["covered"].max().unstack(fill_value=0)
        sns.heatmap(table, cmap="YlGnBu", vmin=0, vmax=1, ax=ax)
    else:
        ax.text(.5, .5, "No project recommendations", ha="center", va="center", transform=ax.transAxes)
    ax.set_title("Recommended project skill coverage"); save(fig, "04_skill_gap_coverage.png")

    metric_names = ["precision_at_k", "recall_at_k", "f1_at_k", "mrr", "ndcg_at_k", "recommendation_coverage", "skill_gap_coverage", "recommendation_diversity"]
    eval_rows = []
    for kind, group in metrics.get("overall", {}).items():
        for strategy, values in group.items():
            for metric in metric_names:
                eval_rows.append({"type": kind, "strategy": strategy, "metric": metric.replace("_", " "), "value": values[metric]})
    fig, ax = plt.subplots(figsize=(12, 5))
    if eval_rows:
        sns.barplot(data=pd.DataFrame(eval_rows), x="metric", y="value", hue="strategy", ax=ax)
        ax.set_ylim(0, 1); ax.tick_params(axis="x", rotation=35)
    ax.set_title("Recommendation evaluation metrics"); save(fig, "05_evaluation_metrics.png")

    compare_rows = []
    for kind, group in metrics.get("overall", {}).items():
        for metric in ("precision_at_k", "recall_at_k", "ndcg_at_k"):
            for strategy, values in group.items():
                compare_rows.append({"candidate_type": kind, "metric": metric.replace("_at_k", "@K").replace("_", " "), "strategy": strategy, "value": values[metric]})
    fig, ax = plt.subplots(figsize=(11, 5))
    if compare_rows:
        frame = pd.DataFrame(compare_rows)
        labels = list(dict.fromkeys((row["candidate_type"], row["metric"]) for row in compare_rows))
        x = np.arange(len(labels))
        width = .36
        for offset, strategy in ((-width / 2, "personalized"), (width / 2, "baseline")):
            values = [float(frame.loc[(frame["candidate_type"] == kind) & (frame["metric"] == metric) & (frame["strategy"] == strategy), "value"].iloc[0]) for kind, metric in labels]
            ax.bar(x + offset, values, width=width, label=strategy)
        ax.set_xticks(x, [f"{kind}\n{metric}" for kind, metric in labels], rotation=25, ha="right")
        ax.set_ylim(0, 1); ax.legend(title="strategy")
    ax.set_title("Personalized recommender versus baseline"); save(fig, "06_baseline_comparison.png")

    levels = []
    for kind, batches in (("resource", resource_batches), ("project", project_batches)):
        for batch in batches:
            levels.extend({"recommendation_type": kind, "difficulty": item["difficulty"]} for item in batch["recommendations"])
    fig, ax = plt.subplots(figsize=(7, 4))
    if levels:
        frame = pd.DataFrame(levels)
        sns.countplot(data=frame, x="difficulty", hue="recommendation_type", order=["beginner", "intermediate", "advanced"], ax=ax)
    else:
        ax.text(.5, .5, "No recommendations", ha="center", va="center", transform=ax.transAxes)
    ax.set_title("Recommendation difficulty distribution"); save(fig, "07_difficulty_distribution.png")
    return outputs
