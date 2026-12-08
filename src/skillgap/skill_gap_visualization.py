"""Headless plots for current/required skills and deterministic comparisons."""

from __future__ import annotations

from pathlib import Path

import matplotlib

matplotlib.use("Agg", force=True)
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
import seaborn as sns

from .analysis_schema import CareerComparison, CareerSkillGapAnalysis
from .data_validation import CAREERS, SKILLS

PLOT_NAMES = (
    "01_current_vs_required.png",
    "02_career_skill_radar.png",
    "03_weighted_gap_ranking.png",
    "04_career_skill_coverage.png",
    "05_assessment_completeness.png",
    "06_skill_gap_heatmap.png",
)


def generate_skill_gap_visualizations(
    analysis: CareerSkillGapAnalysis,
    comparison: CareerComparison,
    output_dir: str | Path,
) -> list[str]:
    """Create six consistent 0–100 charts; missing measurements remain visibly absent."""
    output = Path(output_dir); output.mkdir(parents=True, exist_ok=True)
    sns.set_theme(style="whitegrid")
    rows = {item.skill: item for item in analysis.skill_analysis}

    def save(index: int) -> None:
        plt.tight_layout()
        plt.savefig(output / PLOT_NAMES[index], dpi=140, bbox_inches="tight")
        plt.close()

    applicable = [skill for skill in SKILLS if rows[skill].required_proficiency is not None]
    positions = np.arange(len(applicable))
    width = .38
    plt.figure(figsize=(max(10, len(applicable) * .9), 5.5))
    required = [rows[skill].required_proficiency for skill in applicable]
    plt.bar(positions - width / 2, required, width, label="Illustrative requirement", color="#4C78A8")
    for index, skill in enumerate(applicable):
        current = rows[skill].current_proficiency
        if current is None:
            plt.text(positions[index] + width / 2, 2, "Unassessed", ha="center", va="bottom", rotation=90, color="#7A5195", fontsize=8)
        else:
            plt.bar(positions[index] + width / 2, current, width, color="#F58518", label="Current proficiency" if index == 0 else None)
    plt.xticks(positions, applicable, rotation=35, ha="right")
    plt.ylim(0, 100); plt.ylabel("Score (0–100)"); plt.title(f"Current versus required skills — {analysis.target_career}"); plt.legend()
    save(0)

    count = len(applicable)
    angles = np.linspace(0, 2 * np.pi, count, endpoint=False).tolist()
    closed_angles = angles + angles[:1]
    current_values = [rows[skill].current_proficiency if rows[skill].current_proficiency is not None else np.nan for skill in applicable]
    required_values = [rows[skill].required_proficiency for skill in applicable]
    plt.figure(figsize=(8, 8)); axis = plt.subplot(111, polar=True)
    axis.set_theta_offset(np.pi / 2); axis.set_theta_direction(-1)
    axis.set_xticks(angles); axis.set_xticklabels(applicable)
    axis.set_ylim(0, 100); axis.set_yticks([20, 40, 60, 80, 100]); axis.set_yticklabels(["20", "40", "60", "80", "100"])
    axis.plot(closed_angles, required_values + required_values[:1], label="Illustrative requirement", color="#4C78A8")
    axis.plot(closed_angles, current_values + current_values[:1], label="Current proficiency (gaps for unassessed)", color="#F58518", marker="o")
    for angle, value, skill in zip(angles, current_values, applicable, strict=True):
        if not np.isfinite(value):
            axis.annotate(f"{skill}: unassessed", (angle, 8), fontsize=7, color="#7A5195")
    axis.set_title(f"Career skill profile — {analysis.target_career}", pad=24); axis.legend(loc="upper right", bbox_to_anchor=(1.35, 1.15))
    save(1)

    gaps = list(analysis.priority_ranked_gaps)
    plt.figure(figsize=(10, max(4, len(gaps) * .45)))
    if gaps:
        plot = pd.DataFrame([{"skill": item.skill, "score": item.priority_score, "priority": item.priority_tier.replace("_", " ")} for item in gaps])
        sns.barplot(data=plot, y="skill", x="score", hue="priority", dodge=False, palette={"high priority": "#D62728", "medium priority": "#FF7F0E", "low priority": "#F2CF5B"})
        plt.xlabel("Weighted gap priority score (points)"); plt.ylabel("Assessed skill gap")
    else:
        plt.axis("off"); plt.text(.5, .60, "No assessed skill gaps", ha="center", transform=plt.gca().transAxes)
    if analysis.unassessed_skills:
        plt.figtext(.5, .02, "Assessment required: " + ", ".join(analysis.unassessed_skills), ha="center", fontsize=9, color="#7A5195")
    plt.title(f"Weighted skill gap priority — {analysis.target_career}")
    save(2)

    careers = list(comparison.careers)
    plt.figure(figsize=(10, 5)); axis = plt.gca()
    x = np.arange(len(careers))
    values = [item.skill_coverage_pct for item in careers]
    for index, value in enumerate(values):
        if value is None:
            axis.text(index, 2, "Unavailable", rotation=90, ha="center", color="#7A5195")
        else:
            axis.bar(index, value, color="#59A14F")
    axis.set_xticks(x); axis.set_xticklabels([item.career for item in careers], rotation=25, ha="right")
    axis.set_ylim(0, 100); axis.set_ylabel("Weighted coverage (%)")
    axis.set_title("Career coverage comparison (partial when assessment is incomplete)")
    save(3)

    plt.figure(figsize=(10, 5)); axis = plt.gca()
    completeness = [item.assessment_completeness_pct for item in careers]
    axis.bar(x, completeness, color="#B279A2")
    axis.set_xticks(x); axis.set_xticklabels([item.career for item in careers], rotation=25, ha="right")
    axis.set_ylim(0, 100); axis.set_ylabel("Applicable assessment weight assessed (%)")
    axis.set_title("Assessment completeness by career")
    save(4)

    matrix = np.full((len(careers), len(SKILLS)), np.nan, dtype=float)
    labels = np.empty((len(careers), len(SKILLS)), dtype=object)
    labels[:] = ""
    for row_index, career_item in enumerate(careers):
        for col_index, skill_item in enumerate(career_item.skill_analysis):
            if skill_item.assessment_status == "not_applicable":
                labels[row_index, col_index] = "N/A"
            elif skill_item.assessment_status == "unassessed":
                labels[row_index, col_index] = "—"
            else:
                matrix[row_index, col_index] = skill_item.absolute_gap
                labels[row_index, col_index] = f"{skill_item.absolute_gap:.0f}"
    plt.figure(figsize=(14, 5))
    sns.heatmap(matrix, mask=np.isnan(matrix), annot=labels, fmt="", cmap="YlOrRd", vmin=0, vmax=100,
                xticklabels=SKILLS, yticklabels=[item.career for item in careers], cbar_kws={"label": "Absolute skill gap (score points)"})
    plt.xticks(rotation=40, ha="right"); plt.title("Assessed skill gaps across careers (— unassessed; N/A undefined requirement)")
    save(5)
    return list(PLOT_NAMES)
