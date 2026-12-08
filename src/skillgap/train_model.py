"""Train, compare, tune, evaluate, and persist the experimental classifier."""

from __future__ import annotations

import argparse
import json
import platform
from datetime import datetime, timezone
from importlib.metadata import version
from pathlib import Path
from typing import Any

from . import __version__ as PACKAGE_VERSION
from .data_validation import CAREERS, SKILLS
from .evaluate_model import evaluate_candidates, write_evaluation_reports
from .model_persistence import save_model
from .model_registry import MODEL_NAMES, RANDOM_SEED, build_classifier
from .training_data import DEFAULT_DATASET, load_training_data, split_training_data
from .tune_model import tune_models

ROOT = Path(__file__).resolve().parents[2]
DEFAULT_REPORT_DIR = ROOT / "reports/ml"
DEFAULT_MODEL_DIR = ROOT / "models"
SYNTHETIC_LIMITATIONS = (
    "The profiles and career labels are synthetic generator outputs. Their classification performance "
    "does not establish real-world career suitability, employability, or student ability."
)


def run_training(dataset_path: str | Path = DEFAULT_DATASET, *, report_dir: str | Path = DEFAULT_REPORT_DIR,
                 model_dir: str | Path = DEFAULT_MODEL_DIR, random_seed: int = RANDOM_SEED,
                 cv_folds: int = 5, tune: bool = True) -> dict[str, Any]:
    """Run deterministic training-only selection and one final held-out evaluation."""
    profiles, provenance = load_training_data(dataset_path)
    parts = split_training_data(profiles, random_seed=random_seed)
    X_train, y_train = parts["X_train"], parts["y_train"]
    candidate_metrics = evaluate_candidates(X_train, y_train, random_seed=random_seed, cv_folds=cv_folds)
    tuning_results = tune_models(X_train, y_train, random_seed=random_seed, cv_folds=cv_folds) if tune else {}

    choices: list[tuple[str, float, dict[str, Any] | None]] = [
        (name, metrics["macro_f1_mean"], None) for name, metrics in candidate_metrics.items()
    ]
    for name, details in tuning_results.items():
        choices.append((name, details["best_macro_f1"], details["best_params"]))
    selected_name, selected_cv_f1, selected_params = max(choices, key=lambda item: (item[1], item[0] == "dummy"))
    if selected_params is not None:
        selected_model = tuning_results[selected_name]["best_estimator"]
    else:
        selected_model = build_classifier(selected_name, random_seed=random_seed)
        selected_model.fit(X_train, y_train)
    cv_selection = {
        "selected_macro_f1_mean": float(selected_cv_f1),
        "selected_macro_f1_std": float(
            tuning_results[selected_name]["best_std_macro_f1"] if selected_params is not None
            else candidate_metrics[selected_name]["macro_f1_std"]
        ),
        "candidate_model_count": len(MODEL_NAMES),
        "tuning_enabled": tune,
    }
    report = write_evaluation_reports(
        report_dir, candidate_metrics, tuning_results, selected_name, selected_model,
        X_train, y_train, parts["X_test"], parts["y_test"], random_seed=random_seed,
    )
    dependencies = {name: version(name) for name in ("numpy", "pandas", "scikit-learn", "matplotlib", "seaborn", "joblib")}
    metadata = {
        "model_name": selected_name,
        "model_version": PACKAGE_VERSION,
        "training_timestamp_utc": datetime.now(timezone.utc).isoformat(),
        "feature_names": list(SKILLS),
        "career_labels": list(CAREERS),
        "training_dataset_size": len(X_train),
        "training_dataset_rows_total": len(profiles),
        "dataset_sha256": provenance["sha256"],
        "dataset_source_path": provenance["source_path"],
        "random_seed": random_seed,
        "selected_hyperparameters": selected_params or selected_model.named_steps["classifier"].get_params(deep=False),
        "cross_validation_results": cv_selection,
        "candidate_cross_validation_results": candidate_metrics,
        "final_test_results": report["final_test"],
        "python_version": platform.python_version(),
        "dependency_versions": dependencies,
        "synthetic_data": True,
        "synthetic_data_limitations": SYNTHETIC_LIMITATIONS,
        "split": parts["split_metadata"],
    }
    save_model(selected_model, metadata, model_dir)
    report_path = Path(report_dir)
    comparison = [
        "| Model | CV accuracy | CV macro precision | CV macro recall | CV macro F1 ± SD | CV weighted F1 | Mean fit seconds/fold | Tuned CV macro F1 |",
        "|---|---:|---:|---:|---:|---:|---:|---:|",
    ]
    for name, metrics in candidate_metrics.items():
        tuned = tuning_results.get(name, {})
        tuned_score = f"{tuned['best_macro_f1']:.4f} ± {tuned['best_std_macro_f1']:.4f}" if tuned else "—"
        comparison.append(
            f"| {name} | {metrics['accuracy_mean']:.4f} ± {metrics['accuracy_std']:.4f} "
            f"| {metrics['macro_precision_mean']:.4f} | {metrics['macro_recall_mean']:.4f} "
            f"| {metrics['macro_f1_mean']:.4f} ± {metrics['macro_f1_std']:.4f} "
            f"| {metrics['weighted_f1_mean']:.4f} | {metrics['training_time_seconds']:.4f} | {tuned_score} |"
        )
    test_metrics = report["final_test"]
    evaluation_md = "\n".join([
        "# Generated model evaluation results", "",
        "All reported values below are computed by this run from the synthetic dataset; they are not hardcoded.", "",
        f"Training rows: {len(parts['X_train'])}; untouched test rows: {len(parts['X_test'])}; features: {len(SKILLS)}.",
        f"Selected model: **{selected_name}** using training-only CV macro F1 ({selected_cv_f1:.4f} ± {cv_selection['selected_macro_f1_std']:.4f}).",
        f"Selected parameters: `{json.dumps(metadata['selected_hyperparameters'], sort_keys=True)}`.", "",
        *comparison, "", "## Untouched test partition", "",
        f"Accuracy: {test_metrics['accuracy']:.4f}; macro precision: {test_metrics['macro_precision']:.4f}; "
        f"macro recall: {test_metrics['macro_recall']:.4f}; macro F1: {test_metrics['macro_f1']:.4f}; "
        f"weighted F1: {test_metrics['weighted_f1']:.4f}.", "",
        "## Per-class metrics", "", "| Career label | Precision | Recall | F1 |", "|---|---:|---:|---:|",
        *[f"| {career} | {test_metrics['per_class'][career]['precision']:.4f} | {test_metrics['per_class'][career]['recall']:.4f} | {test_metrics['per_class'][career]['f1-score']:.4f} |" for career in CAREERS],
        "", SYNTHETIC_LIMITATIONS, "",
    ])
    (report_path / "model_evaluation.md").write_text(evaluation_md, encoding="utf-8")
    (report_path / "model_card.md").write_text("\n".join([
        "# Generated model card", "", f"Selected model: {selected_name} (version {PACKAGE_VERSION}).",
        f"Training rows: {len(parts['X_train'])}; held-out test rows: {len(parts['X_test'])}.",
        f"Held-out metrics: accuracy {test_metrics['accuracy']:.4f}; macro F1 {test_metrics['macro_f1']:.4f}; weighted F1 {test_metrics['weighted_f1']:.4f}.",
        "", "Intended use: experimental learning demonstrations using generated skill-score profiles.",
        "Unsupported uses: hiring, admissions, employability ranking, consequential advising, or judgments about a student's ability.",
        "", f"{SYNTHETIC_LIMITATIONS}", "", "The score patterns and labels come from manually designed synthetic distributions. "
        "The model can reproduce these assumptions and their limitations. Class probability outputs are not calibrated confidence or suitability scores.",
        "", "See `model_metrics.json`, `cross_validation_comparison.csv`, and `model_evaluation.md` for the complete run metrics.", "",
    ]), encoding="utf-8")
    (Path(report_dir) / "training_summary.json").write_text(
        json.dumps({
            "training_rows": len(parts["X_train"]), "test_rows": len(parts["X_test"]),
            "training_features": len(SKILLS), "selected_model": selected_name,
            "selected_hyperparameters": metadata["selected_hyperparameters"],
            "selection_cv": cv_selection, "dataset_provenance": provenance,
        }, indent=2, allow_nan=False) + "\n", encoding="utf-8",
    )
    return {"metadata": metadata, "report": report, "candidate_metrics": candidate_metrics, "tuning_results": tuning_results, "parts": parts}


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data", type=Path, default=DEFAULT_DATASET)
    parser.add_argument("--report-dir", type=Path, default=DEFAULT_REPORT_DIR)
    parser.add_argument("--model-dir", type=Path, default=DEFAULT_MODEL_DIR)
    parser.add_argument("--seed", type=int, default=RANDOM_SEED)
    parser.add_argument("--cv-folds", type=int, default=5)
    parser.add_argument("--skip-tuning", action="store_true", help="Run default model comparison only (development use)")
    args = parser.parse_args()
    result = run_training(args.data, report_dir=args.report_dir, model_dir=args.model_dir,
                          random_seed=args.seed, cv_folds=args.cv_folds, tune=not args.skip_tuning)
    print(json.dumps({"selected_model": result["metadata"]["model_name"],
                      "selected_hyperparameters": result["metadata"]["selected_hyperparameters"],
                      "training_rows": result["metadata"]["training_dataset_size"],
                      "test_metrics": result["metadata"]["final_test_results"]}, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
