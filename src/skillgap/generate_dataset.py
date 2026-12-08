"""Generate reproducible illustrative datasets for SkillGap."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

from .data_validation import (
    CAREERS,
    SKILLS,
    validate_datasets,
)

PROJECT_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_OUTPUT_DIR = PROJECT_ROOT / "data" / "raw"
REQUIREMENT_SOURCE = (
    "Illustrative manually defined requirements; not verified industry standards."
)

# These four role/skill pairs are intentionally omitted from the illustrative
# requirements. An omitted pair does not mean the skill is irrelevant.
EXPECTED_CAREER_REQUIREMENT_OMISSIONS = frozenset(
    {
        ("Machine Learning Engineer", "web_development"),
        ("Data Scientist", "web_development"),
        ("Backend Developer", "deep_learning"),
        ("Data Engineer", "deep_learning"),
    }
)

# Mean skill scores are deliberately distinct but overlap. They are synthetic
# labels for demonstrating a workflow, not claims about real career fit.
CAREER_MEANS: dict[str, dict[str, float]] = {
    "Machine Learning Engineer": {
        "python": 86, "sql": 63, "statistics": 78, "machine_learning": 88,
        "deep_learning": 80, "web_development": 36, "data_structures": 77,
        "cloud_computing": 59, "database_management": 56, "data_visualization": 66,
    },
    "Data Scientist": {
        "python": 82, "sql": 74, "statistics": 87, "machine_learning": 75,
        "deep_learning": 55, "web_development": 27, "data_structures": 67,
        "cloud_computing": 47, "database_management": 60, "data_visualization": 85,
    },
    "Backend Developer": {
        "python": 75, "sql": 82, "statistics": 51, "machine_learning": 30,
        "deep_learning": 22, "web_development": 86, "data_structures": 80,
        "cloud_computing": 68, "database_management": 86, "data_visualization": 48,
    },
    "Data Engineer": {
        "python": 76, "sql": 87, "statistics": 53, "machine_learning": 41,
        "deep_learning": 26, "web_development": 49, "data_structures": 75,
        "cloud_computing": 84, "database_management": 89, "data_visualization": 65,
    },
}
SKILL_STANDARD_DEVIATIONS = {
    "python": 17,
    "sql": 18,
    "statistics": 18,
    "machine_learning": 18,
    "deep_learning": 19,
    "web_development": 20,
    "data_structures": 17,
    "cloud_computing": 20,
    "database_management": 18,
    "data_visualization": 19,
}

# The third number is an unnormalized relative importance used only to
# calculate normalized weights within each career.
CAREER_REQUIREMENTS: dict[str, dict[str, tuple[int, float]]] = {
    "Machine Learning Engineer": {
        "python": (80, 1.4), "sql": (55, 0.7), "statistics": (75, 1.0),
        "machine_learning": (82, 1.5), "deep_learning": (70, 1.1),
        "data_structures": (68, 0.9), "cloud_computing": (55, 0.7),
        "database_management": (50, 0.5), "data_visualization": (50, 0.4),
    },
    "Data Scientist": {
        "python": (78, 1.2), "sql": (65, 0.9), "statistics": (82, 1.5),
        "machine_learning": (70, 1.2), "deep_learning": (45, 0.5),
        "data_structures": (58, 0.6), "cloud_computing": (40, 0.4),
        "database_management": (50, 0.5), "data_visualization": (75, 1.2),
    },
    "Backend Developer": {
        "python": (70, 1.0), "sql": (75, 1.2), "statistics": (35, 0.3),
        "machine_learning": (20, 0.2), "web_development": (75, 1.3),
        "data_structures": (72, 1.1), "cloud_computing": (55, 0.7),
        "database_management": (78, 1.4), "data_visualization": (30, 0.2),
    },
    "Data Engineer": {
        "python": (70, 1.0), "sql": (80, 1.4), "statistics": (38, 0.3),
        "machine_learning": (30, 0.3), "web_development": (40, 0.3),
        "data_structures": (68, 0.8), "cloud_computing": (76, 1.2),
        "database_management": (82, 1.5), "data_visualization": (45, 0.4),
    },
}

# URLs are official documentation or public educational materials. Two
# statistics records are explicitly unverified because the source pages could
# not be opened to inspect their full content during preparation.
RESOURCE_RECORDS: tuple[dict[str, Any], ...] = (
    {"title": "The Python Tutorial", "skill": "python", "difficulty": "beginner", "resource_type": "tutorial", "url": "https://docs.python.org/3/tutorial/", "estimated_hours": 8, "prerequisites": "none", "source": "Python Software Foundation", "verification_status": "verified"},
    {"title": "Python Data Structures", "skill": "python", "difficulty": "intermediate", "resource_type": "documentation", "url": "https://docs.python.org/3/tutorial/datastructures.html", "estimated_hours": 4, "prerequisites": "python", "source": "Python Software Foundation", "verification_status": "verified"},
    {"title": "Asyncio: Asynchronous I/O", "skill": "python", "difficulty": "advanced", "resource_type": "documentation", "url": "https://docs.python.org/3/library/asyncio.html", "estimated_hours": 6, "prerequisites": "python", "source": "Python Software Foundation", "verification_status": "verified"},
    {"title": "PostgreSQL Tutorial", "skill": "sql", "difficulty": "beginner", "resource_type": "tutorial", "url": "https://www.postgresql.org/docs/current/tutorial.html", "estimated_hours": 5, "prerequisites": "none", "source": "PostgreSQL Global Development Group", "verification_status": "verified"},
    {"title": "PostgreSQL Queries", "skill": "sql", "difficulty": "intermediate", "resource_type": "documentation", "url": "https://www.postgresql.org/docs/current/queries.html", "estimated_hours": 4, "prerequisites": "sql", "source": "PostgreSQL Global Development Group", "verification_status": "verified"},
    {"title": "PostgreSQL Indexes", "skill": "sql", "difficulty": "advanced", "resource_type": "documentation", "url": "https://www.postgresql.org/docs/current/indexes.html", "estimated_hours": 5, "prerequisites": "sql;database_management", "source": "PostgreSQL Global Development Group", "verification_status": "verified"},
    {"title": "OpenIntro Statistics", "skill": "statistics", "difficulty": "beginner", "resource_type": "textbook", "url": "https://www.openintro.org/book/os/", "estimated_hours": 12, "prerequisites": "none", "source": "OpenIntro", "verification_status": "verified"},
    {"title": "STAT 501: Regression Methods", "skill": "statistics", "difficulty": "intermediate", "resource_type": "course", "url": "https://online.stat.psu.edu/statprogram/stat501", "estimated_hours": 18, "prerequisites": "statistics", "source": "Penn State STAT ONLINE", "verification_status": "unverified"},
    {"title": "NIST/SEMATECH e-Handbook of Statistical Methods", "skill": "statistics", "difficulty": "advanced", "resource_type": "reference", "url": "https://www.itl.nist.gov/div898/handbook/", "estimated_hours": 16, "prerequisites": "statistics", "source": "National Institute of Standards and Technology", "verification_status": "unverified"},
    {"title": "Getting Started with Scikit-learn", "skill": "machine_learning", "difficulty": "beginner", "resource_type": "documentation", "url": "https://scikit-learn.org/stable/getting_started.html", "estimated_hours": 5, "prerequisites": "python", "source": "Scikit-learn contributors", "verification_status": "verified"},
    {"title": "Supervised Learning Guide", "skill": "machine_learning", "difficulty": "intermediate", "resource_type": "documentation", "url": "https://scikit-learn.org/stable/supervised_learning.html", "estimated_hours": 10, "prerequisites": "python;statistics", "source": "Scikit-learn contributors", "verification_status": "verified"},
    {"title": "Model Selection and Evaluation", "skill": "machine_learning", "difficulty": "advanced", "resource_type": "documentation", "url": "https://scikit-learn.org/stable/model_selection.html", "estimated_hours": 8, "prerequisites": "machine_learning;statistics", "source": "Scikit-learn contributors", "verification_status": "verified"},
    {"title": "Learn the Basics with PyTorch", "skill": "deep_learning", "difficulty": "beginner", "resource_type": "tutorial", "url": "https://docs.pytorch.org/tutorials/beginner/basics/intro.html", "estimated_hours": 8, "prerequisites": "python", "source": "PyTorch contributors", "verification_status": "verified"},
    {"title": "Deep Learning with PyTorch: 60 Minute Blitz", "skill": "deep_learning", "difficulty": "intermediate", "resource_type": "tutorial", "url": "https://docs.pytorch.org/tutorials/beginner/deep_learning_60min_blitz.html", "estimated_hours": 5, "prerequisites": "python;machine_learning", "source": "PyTorch contributors", "verification_status": "verified"},
    {"title": "Getting Started with Distributed Data Parallel", "skill": "deep_learning", "difficulty": "advanced", "resource_type": "tutorial", "url": "https://docs.pytorch.org/tutorials/intermediate/ddp_tutorial.html", "estimated_hours": 8, "prerequisites": "deep_learning;cloud_computing", "source": "PyTorch contributors", "verification_status": "verified"},
    {"title": "MDN: Getting Started with Web Development", "skill": "web_development", "difficulty": "beginner", "resource_type": "tutorial", "url": "https://developer.mozilla.org/en-US/docs/Learn_web_development/Getting_started", "estimated_hours": 8, "prerequisites": "none", "source": "MDN Web Docs contributors", "verification_status": "verified"},
    {"title": "MDN Core Web Development Modules", "skill": "web_development", "difficulty": "intermediate", "resource_type": "course", "url": "https://developer.mozilla.org/en-US/docs/Learn_web_development/Core", "estimated_hours": 20, "prerequisites": "web_development", "source": "MDN Web Docs contributors", "verification_status": "verified"},
    {"title": "MDN Web Performance", "skill": "web_development", "difficulty": "advanced", "resource_type": "guide", "url": "https://developer.mozilla.org/en-US/docs/Learn_web_development/Extensions/Performance", "estimated_hours": 6, "prerequisites": "web_development", "source": "MDN Web Docs contributors", "verification_status": "verified"},
    {"title": "Python Data Structures", "skill": "data_structures", "difficulty": "beginner", "resource_type": "documentation", "url": "https://docs.python.org/3/tutorial/datastructures.html", "estimated_hours": 4, "prerequisites": "python", "source": "Python Software Foundation", "verification_status": "verified"},
    {"title": "MIT 6.006: Introduction to Algorithms", "skill": "data_structures", "difficulty": "intermediate", "resource_type": "course", "url": "https://ocw.mit.edu/courses/6-006-introduction-to-algorithms-spring-2020/", "estimated_hours": 24, "prerequisites": "python", "source": "MIT OpenCourseWare", "verification_status": "verified"},
    {"title": "MIT 6.046: Design and Analysis of Algorithms", "skill": "data_structures", "difficulty": "advanced", "resource_type": "course", "url": "https://ocw.mit.edu/courses/6-046j-design-and-analysis-of-algorithms-spring-2015/", "estimated_hours": 30, "prerequisites": "data_structures;statistics", "source": "MIT OpenCourseWare", "verification_status": "verified"},
    {"title": "AWS Cloud Overview", "skill": "cloud_computing", "difficulty": "beginner", "resource_type": "documentation", "url": "https://docs.aws.amazon.com/whitepapers/latest/aws-overview/introduction.html", "estimated_hours": 3, "prerequisites": "none", "source": "Amazon Web Services", "verification_status": "verified"},
    {"title": "AWS Cloud Practitioner Essentials", "skill": "cloud_computing", "difficulty": "intermediate", "resource_type": "course", "url": "https://aws.amazon.com/training/learn-about/cloud-practitioner/", "estimated_hours": 12, "prerequisites": "cloud_computing", "source": "Amazon Web Services Training", "verification_status": "verified"},
    {"title": "AWS Well-Architected Framework", "skill": "cloud_computing", "difficulty": "advanced", "resource_type": "framework", "url": "https://docs.aws.amazon.com/wellarchitected/latest/framework/welcome.html", "estimated_hours": 8, "prerequisites": "cloud_computing", "source": "Amazon Web Services", "verification_status": "verified"},
    {"title": "PostgreSQL Tutorial", "skill": "database_management", "difficulty": "beginner", "resource_type": "tutorial", "url": "https://www.postgresql.org/docs/current/tutorial.html", "estimated_hours": 5, "prerequisites": "sql", "source": "PostgreSQL Global Development Group", "verification_status": "verified"},
    {"title": "PostgreSQL Data Definition", "skill": "database_management", "difficulty": "intermediate", "resource_type": "documentation", "url": "https://www.postgresql.org/docs/current/ddl.html", "estimated_hours": 6, "prerequisites": "sql;database_management", "source": "PostgreSQL Global Development Group", "verification_status": "verified"},
    {"title": "PostgreSQL Backup and Restore", "skill": "database_management", "difficulty": "advanced", "resource_type": "documentation", "url": "https://www.postgresql.org/docs/current/backup.html", "estimated_hours": 5, "prerequisites": "database_management", "source": "PostgreSQL Global Development Group", "verification_status": "verified"},
    {"title": "Matplotlib Quick Start Guide", "skill": "data_visualization", "difficulty": "beginner", "resource_type": "tutorial", "url": "https://matplotlib.org/stable/users/explain/quick_start.html", "estimated_hours": 4, "prerequisites": "python", "source": "Matplotlib contributors", "verification_status": "verified"},
    {"title": "Seaborn User Guide and Tutorial", "skill": "data_visualization", "difficulty": "intermediate", "resource_type": "tutorial", "url": "https://seaborn.pydata.org/tutorial.html", "estimated_hours": 6, "prerequisites": "python;statistics", "source": "Seaborn contributors", "verification_status": "verified"},
    {"title": "Matplotlib Interactive Figures", "skill": "data_visualization", "difficulty": "advanced", "resource_type": "documentation", "url": "https://matplotlib.org/stable/users/explain/figure/interactive.html", "estimated_hours": 5, "prerequisites": "data_visualization", "source": "Matplotlib contributors", "verification_status": "verified"},
)

# project tuple: title, description, skills, difficulty, prerequisites,
# hours, relevant careers. Six records are provided for each career.
PROJECT_RECORDS: tuple[tuple[str, str, str, str, str, int, str], ...] = (
    ("Tabular Classification Baseline", "Build and compare a simple classification baseline on a small public dataset; report a held-out score and confusion matrix.", "python;statistics;machine_learning", "beginner", "python", 8, "Machine Learning Engineer;Data Scientist"),
    ("Model Error Review Notebook", "Inspect false positives and false negatives from a small classifier and document which groups of examples are difficult.", "python;machine_learning;data_visualization", "beginner", "python;statistics", 10, "Machine Learning Engineer;Data Scientist"),
    ("Feature Pipeline Comparison", "Compare two documented feature transformation pipelines with a fixed train/test split and reproducible configuration.", "python;statistics;machine_learning;data_structures", "intermediate", "python;statistics", 16, "Machine Learning Engineer;Data Scientist"),
    ("Image Classifier Experiment", "Train a compact image classifier on an openly available learning dataset and record model, data, and evaluation choices.", "python;machine_learning;deep_learning", "intermediate", "python;machine_learning", 20, "Machine Learning Engineer"),
    ("Model Monitoring Simulator", "Create a local batch evaluation tool that flags changes in input distributions and writes a clear model health report.", "python;statistics;machine_learning;data_visualization", "advanced", "machine_learning;statistics", 24, "Machine Learning Engineer;Data Scientist"),
    ("Distributed Training Benchmark", "Compare single-process and distributed training on a small model, recording runtime and reproducibility constraints.", "python;deep_learning;cloud_computing;data_structures", "advanced", "deep_learning;cloud_computing", 30, "Machine Learning Engineer"),
    ("Exploratory Sales Analysis", "Analyze an openly licensed sample sales table, summarize missingness and distributions, and present a concise set of plots.", "python;sql;statistics;data_visualization", "beginner", "python;sql", 8, "Data Scientist"),
    ("SQL Cohort Metrics", "Use joins and grouped queries on a toy commerce schema to calculate cohort retention and verify totals.", "sql;database_management;statistics", "beginner", "sql", 8, "Data Scientist;Data Engineer"),
    ("A/B Test Analysis", "Analyze a simulated experiment with confidence intervals, an explicit outcome metric, and a limitations section.", "python;statistics;data_visualization", "intermediate", "python;statistics", 12, "Data Scientist"),
    ("Churn Risk Feature Study", "Construct a reproducible feature table and compare a simple model with a non-model baseline on a public sample dataset.", "python;sql;statistics;machine_learning", "intermediate", "python;sql;statistics", 18, "Data Scientist;Machine Learning Engineer"),
    ("Forecasting Method Benchmark", "Compare naïve and statistical forecasts on a public time series using time-ordered evaluation and documented errors.", "python;statistics;data_visualization", "advanced", "python;statistics", 22, "Data Scientist"),
    ("Dataset Quality Report", "Build a reusable report for schema, missing values, range checks, and distribution summaries across several sample tables.", "python;statistics;database_management;data_visualization", "advanced", "python;sql;statistics", 20, "Data Scientist;Data Engineer"),
    ("Library Inventory API", "Create a small REST service for books and loans with input validation and tests against an in-memory data store.", "python;web_development;data_structures", "beginner", "python", 10, "Backend Developer"),
    ("Command-Line Notes Service", "Implement a minimal notes service with clear request and response structures and automated unit tests.", "python;web_development;data_structures", "beginner", "python", 8, "Backend Developer"),
    ("URL Shortener with SQL", "Build a URL-shortening API backed by relational tables and add tests for duplicate and missing records.", "python;sql;web_development;database_management", "intermediate", "python;sql;web_development", 18, "Backend Developer;Data Engineer"),
    ("Background Job Queue", "Add a small background task workflow to an API and record task state in a database with safe retry behavior.", "python;web_development;database_management;cloud_computing", "intermediate", "python;web_development;database_management", 22, "Backend Developer;Data Engineer"),
    ("Multi-Tenant Booking API", "Design a tenant-aware booking service with database constraints and tests that prevent cross-tenant record access.", "python;sql;web_development;database_management;cloud_computing", "advanced", "web_development;database_management", 28, "Backend Developer"),
    ("API Load and Failure Report", "Run repeatable local load scenarios against a toy API and summarize latency, errors, and database query bottlenecks.", "python;web_development;database_management;data_visualization", "advanced", "web_development;sql;database_management", 24, "Backend Developer"),
    ("CSV to PostgreSQL Loader", "Load a small public CSV into a local PostgreSQL table with explicit column types and row-count checks.", "python;sql;database_management", "beginner", "python;sql", 8, "Data Engineer"),
    ("Batch Weather Aggregation", "Transform a small public weather dataset into daily aggregates and publish a queryable summary table.", "python;sql;database_management;data_visualization", "beginner", "python;sql", 10, "Data Engineer;Data Scientist"),
    ("Incremental ETL with Quality Checks", "Create an incremental extract-transform-load process that records processed inputs and stops on schema violations.", "python;sql;database_management;cloud_computing", "intermediate", "python;sql;database_management", 20, "Data Engineer"),
    ("Analytics Star Schema", "Model a small event dataset as a fact table and dimensions, then compare analytical queries before and after indexing.", "sql;database_management;data_structures", "intermediate", "sql;database_management", 16, "Data Engineer;Data Scientist"),
    ("Event Log Processing Pipeline", "Build a local event ingestion pipeline that handles duplicate events and produces partitioned daily outputs.", "python;sql;cloud_computing;data_structures;database_management", "advanced", "python;sql;cloud_computing", 28, "Data Engineer"),
    ("Partitioned Data Lake Layout", "Compare partition layouts for a generated event dataset and document scan volume, query assumptions, and tradeoffs.", "python;sql;cloud_computing;database_management;data_visualization", "advanced", "sql;cloud_computing;database_management", 24, "Data Engineer"),
)


def generate_student_profiles(
    students_per_career: int = 250,
    seed: int = 42,
) -> pd.DataFrame:
    """Generate balanced synthetic skill profiles with clipped normal scores."""
    if isinstance(students_per_career, bool) or not isinstance(students_per_career, int):
        raise ValueError("students_per_career must be a positive integer.")
    if students_per_career <= 0:
        raise ValueError("students_per_career must be a positive integer.")
    if isinstance(seed, bool) or not isinstance(seed, int):
        raise ValueError("seed must be an integer.")
    if seed < 0:
        raise ValueError("seed must be a non-negative integer.")

    rng = np.random.default_rng(seed)
    records: list[dict[str, Any]] = []
    student_number = 1
    for career in CAREERS:
        means = np.array([CAREER_MEANS[career][skill] for skill in SKILLS], dtype=float)
        deviations = np.array([SKILL_STANDARD_DEVIATIONS[skill] for skill in SKILLS], dtype=float)
        scores = np.rint(rng.normal(loc=means, scale=deviations, size=(students_per_career, len(SKILLS))))
        scores = np.clip(scores, 0, 100).astype(np.int64)
        for row in scores:
            record = {skill: int(score) for skill, score in zip(SKILLS, row, strict=True)}
            record.update(
                student_id=f"SYN-{student_number:06d}",
                career=career,
                is_synthetic=True,
            )
            records.append(record)
            student_number += 1

    frame = pd.DataFrame.from_records(records, columns=(
        "student_id", *SKILLS, "career", "is_synthetic"
    ))
    return frame.iloc[rng.permutation(len(frame))].reset_index(drop=True)


def generate_career_requirements() -> pd.DataFrame:
    """Create illustrative score thresholds and normalized career weights."""
    records: list[dict[str, Any]] = []
    for career in CAREERS:
        requirements = CAREER_REQUIREMENTS[career]
        weight_total = sum(relative_weight for _, relative_weight in requirements.values())
        for skill, (required_score, relative_weight) in requirements.items():
            records.append(
                {
                    "career": career,
                    "skill": skill,
                    "required_score": required_score,
                    "importance_weight": relative_weight / weight_total,
                    "requirement_source": REQUIREMENT_SOURCE,
                }
            )
    return pd.DataFrame.from_records(records)


def generate_learning_resources() -> pd.DataFrame:
    """Return vetted or explicitly unverified public learning resources."""
    records = [
        {"resource_id": f"RES-{index:03d}", **resource}
        for index, resource in enumerate(RESOURCE_RECORDS, start=1)
    ]
    return pd.DataFrame.from_records(records)


def generate_project_recommendations() -> pd.DataFrame:
    """Return 24 scoped projects covering all careers and difficulty levels."""
    records = []
    for index, project in enumerate(PROJECT_RECORDS, start=1):
        title, description, skills, difficulty, prerequisites, hours, careers = project
        records.append(
            {
                "project_id": f"PROJ-{index:03d}",
                "title": title,
                "description": description,
                "skills": skills,
                "difficulty": difficulty,
                "prerequisites": prerequisites,
                "estimated_hours": hours,
                "relevant_careers": careers,
            }
        )
    return pd.DataFrame.from_records(records)


def validate_generated_datasets(datasets: dict[str, pd.DataFrame]) -> None:
    """Public validation entry point used before CSV export."""
    validate_datasets(datasets)


def export_datasets(
    datasets: dict[str, pd.DataFrame],
    output_dir: str | Path = DEFAULT_OUTPUT_DIR,
) -> dict[str, Path]:
    """Validate and export all datasets to CSV under output_dir."""
    validate_generated_datasets(datasets)
    directory = Path(output_dir)
    directory.mkdir(parents=True, exist_ok=True)
    outputs: dict[str, Path] = {}
    for name, frame in datasets.items():
        path = directory / f"{name}.csv"
        frame.to_csv(path, index=False)
        outputs[name] = path
    return outputs


def generate_dataset_summary(datasets: dict[str, pd.DataFrame]) -> dict[str, Any]:
    """Create JSON-serializable row, schema, and label summaries."""
    summary: dict[str, Any] = {}
    for name, frame in datasets.items():
        details: dict[str, Any] = {
            "rows": int(len(frame)),
            "columns": list(frame.columns),
            "dtypes": {column: str(dtype) for column, dtype in frame.dtypes.items()},
        }
        if "career" in frame:
            details["career_counts"] = {
                str(key): int(value)
                for key, value in frame["career"].value_counts().sort_index().items()
            }
        if name == "students":
            details["is_synthetic_count"] = int(frame["is_synthetic"].sum())
            details["skill_score_summary"] = {
                skill: {
                    "mean": round(float(frame[skill].mean()), 2),
                    "standard_deviation": round(float(frame[skill].std(ddof=0)), 2),
                    "minimum": int(frame[skill].min()),
                    "maximum": int(frame[skill].max()),
                }
                for skill in SKILLS
            }
        summary[name] = details
    return summary


def generate_all_datasets(
    output_dir: str | Path = DEFAULT_OUTPUT_DIR,
    *,
    students_per_career: int = 250,
    seed: int = 42,
) -> dict[str, pd.DataFrame]:
    """Generate, validate, and export all four Phase 2 datasets."""
    datasets = {
        "students": generate_student_profiles(students_per_career, seed),
        "career_skills": generate_career_requirements(),
        "resources": generate_learning_resources(),
        "projects": generate_project_recommendations(),
    }
    export_datasets(datasets, output_dir)
    return datasets


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--output-dir",
        type=Path,
        default=DEFAULT_OUTPUT_DIR,
        help="Directory for generated CSV files (default: data/raw).",
    )
    parser.add_argument(
        "--students-per-career",
        type=int,
        default=250,
        help="Number of synthetic student profiles generated for each career.",
    )
    parser.add_argument("--seed", type=int, default=42, help="NumPy random seed.")
    args = parser.parse_args(argv)
    datasets = generate_all_datasets(
        args.output_dir,
        students_per_career=args.students_per_career,
        seed=args.seed,
    )
    print(json.dumps(generate_dataset_summary(datasets), indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
