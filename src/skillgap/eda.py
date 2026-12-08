"""Dataset audit and reproducible exploratory plots for the synthetic data."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any

import matplotlib

matplotlib.use("Agg", force=True)
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
import seaborn as sns

from .data_validation import CAREER_SKILL_COLUMNS, CAREERS, PROJECT_COLUMNS, RESOURCE_COLUMNS, SKILLS, STUDENT_COLUMNS

ROOT = Path(__file__).resolve().parents[2]
PLOT_NAMES = (
    "01_career_distribution.png", "02_skill_score_histograms.png", "03_skill_score_boxplots.png",
    "04_skill_correlation_heatmap.png", "05_career_average_skill_heatmap.png",
    "06_python_vs_machine_learning.png", "07_sql_vs_database_management.png",
    "08_missing_values.png", "09_career_skill_distributions.png", "10_data_quality_before_after.png",
)


def dataset_audit(datasets: dict[str, pd.DataFrame]) -> dict[str, Any]:
    """Summarize schema, shape, missingness, duplicates and cross-table references."""
    expected = {"students", "career_skills", "resources", "projects"}
    if set(datasets) != expected:
        raise ValueError(f"datasets must contain exactly: {', '.join(sorted(expected))}")
    audit: dict[str, Any] = {"tables": {}}
    for name, frame in datasets.items():
        id_col = {"students": "student_id", "career_skills": None, "resources": "resource_id", "projects": "project_id"}[name]
        table: dict[str, Any] = {
            "rows": len(frame), "columns": len(frame.columns), "column_names": list(frame.columns),
            "dtypes": {str(c): str(t) for c, t in frame.dtypes.items()},
            "missing_values": {str(c): int(n) for c, n in frame.isna().sum().items()},
            "exact_duplicate_rows": int(frame.duplicated().sum()),
            "duplicate_ids": int(frame[id_col].duplicated().sum()) if id_col else None,
        }
        numeric_columns = {
            "students": SKILLS,
            "career_skills": ("required_score", "importance_weight"),
            "resources": ("estimated_hours",),
            "projects": ("estimated_hours",),
        }[name]
        table["invalid_numeric_values"] = {
            column: int((frame[column].notna() & pd.to_numeric(frame[column], errors="coerce").isna()).sum())
            for column in numeric_columns
        }
        if name == "students":
            table["career_distribution"] = {str(k): int(v) for k, v in frame["career"].value_counts(dropna=False).items()}
            table["invalid_scores"] = {
                skill: int((pd.to_numeric(frame[skill], errors="coerce").notna() & ~pd.to_numeric(frame[skill], errors="coerce").between(0, 100)).sum())
                for skill in SKILLS
            }
        if name == "career_skills":
            table["duplicate_career_skill_pairs"] = int(frame.duplicated(["career", "skill"]).sum())
        audit["tables"][name] = table
    req = datasets["career_skills"]
    present = set(zip(req["career"], req["skill"], strict=False))
    audit["career_skill_pairs"] = {
        "actual": len(req), "full_product_expected": len(CAREERS) * len(SKILLS),
        "intentionally_undefined": [
            {"career": career, "skill": skill}
            for career in CAREERS for skill in SKILLS if (career, skill) not in present
        ],
        "interpretation": "Undefined thresholds are not evidence that a skill is irrelevant.",
    }
    return audit


def skill_statistics(students: pd.DataFrame) -> dict[str, Any]:
    result: dict[str, Any] = {}
    for skill in SKILLS:
        values = pd.to_numeric(students[skill], errors="coerce").dropna()
        modes = values.mode().tolist()
        q1, q3 = (values.quantile(.25), values.quantile(.75)) if not values.empty else (np.nan, np.nan)
        result[skill] = {
            "count": int(values.count()), "mean": _finite(values.mean()), "median": _finite(values.median()),
            "mode": [_finite(v) for v in modes], "variance": _finite(values.var()),
            "standard_deviation": _finite(values.std()), "min": _finite(values.min()),
            "q1": _finite(q1), "q3": _finite(q3), "max": _finite(values.max()),
            "iqr": _finite(q3 - q1),
        }
    return result


def _finite(value: Any) -> float | None:
    return float(value) if pd.notna(value) and np.isfinite(value) else None


def run_eda(students: pd.DataFrame, output_dir: str | Path, *, datasets: dict[str, pd.DataFrame] | None = None,
            messy_students: pd.DataFrame | None = None,
            clean_students: pd.DataFrame | None = None) -> dict[str, Any]:
    """Write the required ten headless figures plus machine-readable summaries."""
    output = Path(output_dir)
    output.mkdir(parents=True, exist_ok=True)
    sns.set_theme(style="whitegrid")
    tables = datasets or {"students": students}
    audit = dataset_audit(tables) if len(tables) == 4 else None
    numeric = students.loc[:, list(SKILLS)].apply(pd.to_numeric, errors="coerce")
    summary = {
        "rows": len(students), "columns": len(students.columns), "skill_statistics": skill_statistics(students),
        "missing_values": {str(k): int(v) for k, v in students.isna().sum().items()},
        "career_distribution": {str(k): int(v) for k, v in students["career"].value_counts(dropna=False).items()},
        "career_skill_means": students.groupby("career", dropna=False)[list(SKILLS)].mean(numeric_only=True).to_dict(),
        "correlations": numeric.corr().fillna(0).to_dict(),
        "iqr_outlier_counts": {
            skill: int(((numeric[skill] < numeric[skill].quantile(.25) - 1.5 * (numeric[skill].quantile(.75) - numeric[skill].quantile(.25))) |
                        (numeric[skill] > numeric[skill].quantile(.75) + 1.5 * (numeric[skill].quantile(.75) - numeric[skill].quantile(.25)))).sum())
            for skill in SKILLS
        },
        "plots": list(PLOT_NAMES),
    }
    if messy_students is not None:
        summary["dimensions_before_after"] = {
            "messy_input": {"rows": len(messy_students), "columns": len(messy_students.columns)},
            "clean_output": {"rows": len(clean_students), "columns": len(clean_students.columns)} if clean_students is not None else None,
        }
    if messy_students is not None or clean_students is not None:
        summary["data_quality_before_after"] = {
            "before_rows": len(messy_students) if messy_students is not None else len(students),
            "after_rows": len(clean_students) if clean_students is not None else None,
            "before_missing_cells": int(messy_students.isna().sum().sum()) if messy_students is not None else int(students.isna().sum().sum()),
            "after_missing_cells": int(clean_students.isna().sum().sum()) if clean_students is not None else None,
        }
    if audit is not None:
        (output / "dataset_audit.json").write_text(json.dumps(audit, indent=2, allow_nan=False) + "\n", encoding="utf-8")
    (output / "eda_summary.json").write_text(json.dumps(summary, indent=2, allow_nan=False) + "\n", encoding="utf-8")

    def save(name: str) -> None:
        plt.tight_layout()
        plt.savefig(output / name, dpi=130, bbox_inches="tight")
        plt.close()

    plt.figure(figsize=(8, 5)); sns.countplot(data=students, x="career", order=students["career"].value_counts().index); plt.xticks(rotation=20); plt.title("Student career label distribution"); save(PLOT_NAMES[0])
    plt.figure(figsize=(13, 7)); sns.histplot(data=numeric.melt(var_name="skill", value_name="score"), x="score", hue="skill", element="step", stat="density", common_norm=False); plt.title("Skill score distributions"); save(PLOT_NAMES[1])
    plt.figure(figsize=(13, 7)); sns.boxplot(data=numeric, orient="h"); plt.title("Skill score ranges and potential outliers"); save(PLOT_NAMES[2])
    plt.figure(figsize=(10, 8)); sns.heatmap(numeric.corr(), cmap="vlag", center=0, annot=False); plt.title("Skill score correlations"); save(PLOT_NAMES[3])
    means = students.groupby("career")[list(SKILLS)].mean(numeric_only=True)
    plt.figure(figsize=(12, 5)); sns.heatmap(means, cmap="YlGnBu", annot=True, fmt=".1f"); plt.title("Mean skill score by generated career label"); save(PLOT_NAMES[4])
    plt.figure(figsize=(7, 5)); sns.scatterplot(data=students, x="python", y="machine_learning", hue="career", alpha=.65); plt.title("Python and machine learning scores"); save(PLOT_NAMES[5])
    plt.figure(figsize=(7, 5)); sns.scatterplot(data=students, x="sql", y="database_management", hue="career", alpha=.65); plt.title("SQL and database management scores"); save(PLOT_NAMES[6])
    missing = students.isna().sum().sort_values(ascending=False)
    plt.figure(figsize=(11, 4)); sns.barplot(x=missing.index, y=missing.values, color="steelblue"); plt.xticks(rotation=45, ha="right"); plt.title("Missing values by column"); save(PLOT_NAMES[7])
    long = students.melt(id_vars="career", value_vars=list(SKILLS), var_name="skill", value_name="score")
    grid = sns.catplot(data=long, x="career", y="score", col="skill", col_wrap=2, kind="box", sharey=True, height=3.1); grid.set_xticklabels(rotation=35); grid.fig.suptitle("Skill score distributions by generated career label", y=1.02); grid.savefig(output / PLOT_NAMES[8], dpi=130, bbox_inches="tight"); plt.close(grid.fig)
    before_frame = messy_students if messy_students is not None else students
    before = before_frame.isna().sum().sum(); after = clean_students.isna().sum().sum() if clean_students is not None else before
    before_rows = len(before_frame); after_rows = len(clean_students) if clean_students is not None else before_rows
    plt.figure(figsize=(7, 4)); ax = sns.barplot(x=["Input rows", "Clean rows"], y=[before_rows, after_rows], color="slateblue"); ax.set_ylabel("Rows retained"); ax.set_title(f"Data quality: missing cells {before} → {after}"); save(PLOT_NAMES[9])
    return {"summary": summary, "audit": audit}


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data-dir", type=Path, default=ROOT / "data/raw")
    parser.add_argument("--output-dir", type=Path, default=ROOT / "reports/eda")
    parser.add_argument("--clean", type=Path, default=ROOT / "data/processed/students_clean.csv")
    parser.add_argument("--messy", type=Path, default=ROOT / "data/raw/students_messy.csv")
    args = parser.parse_args()
    student_frame = pd.read_csv(args.data_dir / "students.csv")
    data = {name: pd.read_csv(args.data_dir / f"{name}.csv") for name in ("students", "career_skills", "resources", "projects")}
    clean = pd.read_csv(args.clean) if args.clean.is_file() else None
    messy = pd.read_csv(args.messy) if args.messy.is_file() else None
    run_eda(student_frame, args.output_dir, datasets=data, messy_students=messy, clean_students=clean)
    print(f"EDA reports and {len(PLOT_NAMES)} plots written to {args.output_dir}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
