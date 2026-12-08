"""Run the bounded Phase 8 explanation and reliability report pipeline."""

from __future__ import annotations

import argparse
import csv
import json
from pathlib import Path
from typing import Any

import pandas as pd

from .counterfactual import search_counterfactual
from .data_validation import CAREERS, SKILLS
from .explainability_visualization import plot_importance
from .feature_importance import extract_global_importance
from .feature_response import plot_feature_response
from .local_explanations import explain_profile
from .model_inspection import inspect_model
from .model_persistence import load_model
from .model_reliability import evaluate_reliability
from .permutation_importance import run_permutation_importance
from .prediction_uncertainty import assess_prediction
from .sensitivity_analysis import analyze_sensitivity
from .shap_explainer import explain_with_shap
from .training_data import DEFAULT_DATASET, load_training_data, split_training_data


def _json(path: Path, value: Any) -> None:
    path.write_text(json.dumps(value, indent=2, allow_nan=False) + "\n", encoding="utf-8")


def generate_reports(*, profiles_path: str | Path, model_dir: str | Path = "models",
                    dataset_path: str | Path = DEFAULT_DATASET, report_dir: str | Path = "reports/explainability",
                    counterfactual_target: str = "Machine Learning Engineer", permutation_repeats: int = 10,
                    seed: int = 42, summary_path: str | Path | None = None,
                    counterfactual_max_changed_features: int = 2, counterfactual_step: int = 10,
                    counterfactual_min: int = 0, counterfactual_max: int = 100,
                    counterfactual_max_candidates: int = 5000) -> dict[str, Any]:
    output = Path(report_dir)
    output.mkdir(parents=True, exist_ok=True)
    model, metadata = load_model(model_dir)
    inspection = inspect_model(model_dir)
    profiles_raw = json.loads(Path(profiles_path).read_text(encoding="utf-8"))
    profiles = profiles_raw.get("profiles") if isinstance(profiles_raw, dict) else profiles_raw
    if not isinstance(profiles, list) or not profiles:
        raise ValueError("profiles JSON must contain a non-empty list or an object with a 'profiles' list")
    prepared = []
    for item in profiles:
        if not isinstance(item, dict):
            raise ValueError("each profile must be an object")
        profile_id = item.get("profile_id", f"profile_{len(prepared) + 1}")
        unknown = sorted(set(item) - set(SKILLS) - {"profile_id"})
        if unknown:
            raise ValueError(f"unsupported profile field(s): {', '.join(unknown)}")
        values = {skill: item.get(skill) for skill in SKILLS}
        assessed = [v for v in values.values() if v is not None]
        if len(assessed) < 3 or any(isinstance(v, bool) or not isinstance(v, (int, float)) or not 0 <= v <= 100 for v in assessed):
            raise ValueError(f"profile {profile_id!r} requires at least 3 numeric skill scores in [0, 100]")
        prepared.append({"profile_id": str(profile_id), "scores": values})

    training, _ = load_training_data(dataset_path)
    parts = split_training_data(training, random_seed=int(metadata["random_seed"]))
    X_train = parts["X_train"]
    global_result = extract_global_importance(model)
    permutation = run_permutation_importance(model_dir=str(model_dir), dataset_path=str(dataset_path),
                                             seed=seed, repeats=permutation_repeats)
    local = []
    sensitivity = []
    uncertainty = []
    for entry in prepared:
        local.append({"profile_id": entry["profile_id"], **explain_profile(model, entry["scores"], X_train, CAREERS)})
        sensitivity_result = analyze_sensitivity(model, entry["scores"])
        sensitivity.append({"profile_id": entry["profile_id"], **sensitivity_result})
        uncertainty.append({"profile_id": entry["profile_id"], **assess_prediction(
            model, entry["scores"], X_train,
            sensitivity_features=sensitivity_result["sensitive_features"],
        )})

    shap_result = explain_with_shap(model, X_train, pd.DataFrame([item["scores"] for item in prepared], columns=SKILLS),
                                    [str(item) for item in model.named_steps["classifier"].classes_], output_dir=output)
    if shap_result.get("available"):
        for index, result in enumerate(local):
            result["shap_class_contributions"] = shap_result["local_values"][index]
            result["shap_method"] = shap_result["method"]
    else:
        for result in local:
            result["shap_class_contributions"] = None
            result["shap_fallback"] = shap_result["status"]

    # Pick the named example if present; otherwise the first valid profile.
    counter_profile = next((item for item in prepared if item["profile_id"] == "backend_oriented"), prepared[0])
    counterfactual = {"profile_id": counter_profile["profile_id"], **search_counterfactual(
        model, counter_profile["scores"], counterfactual_target,
        max_changed_features=counterfactual_max_changed_features,
        step=counterfactual_step, score_min=counterfactual_min, score_max=counterfactual_max,
        max_candidates=counterfactual_max_candidates,
    )}
    reliability = evaluate_reliability(model_dir=str(model_dir), dataset_path=str(dataset_path),
                                       output_dir=output, bins=10)

    files: list[str] = []
    _json(output / "model_inspection.json", inspection); files.append("model_inspection.json")
    _json(output / "global_feature_importance.json", global_result); files.append("global_feature_importance.json")
    with (output / "global_feature_importance.csv").open("w", encoding="utf-8", newline="") as stream:
        fields = ("feature", "importance", "rank", "class_label", "coefficient", "coefficient_rank")
        writer = csv.DictWriter(stream, fieldnames=fields)
        writer.writeheader()
        writer.writerows([{**item, "class_label": "", "coefficient": "", "coefficient_rank": ""}
                          for item in global_result["items"]])
        for class_label, items in global_result["class_specific"].items():
            writer.writerows([{"feature": item["feature"], "importance": "", "rank": "",
                               "class_label": class_label, "coefficient": item["importance"],
                               "coefficient_rank": item["rank"]} for item in items])
    files.append("global_feature_importance.csv")
    with (output / "permutation_importance.csv").open("w", encoding="utf-8", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=("feature", "mean_importance", "std_importance", "rank"))
        writer.writeheader(); writer.writerows(permutation["items"])
    files.append("permutation_importance.csv")
    _json(output / "permutation_importance.json", permutation); files.append("permutation_importance.json")
    _json(output / "local_explanations.json", {"explanation": "model score contrasts; see method and limitations per profile", "profiles": local})
    files.append("local_explanations.json")
    _json(output / "sensitivity_analysis.json", {"profiles": sensitivity}); files.append("sensitivity_analysis.json")
    _json(output / "counterfactual_examples.json", counterfactual); files.append("counterfactual_examples.json")
    _json(output / "model_reliability.json", reliability); files.append("model_reliability.json")
    _json(output / "prediction_uncertainty.json", {"profiles": uncertainty}); files.append("prediction_uncertainty.json")
    _json(output / "shap_explanations.json", shap_result); files.append("shap_explanations.json")

    plots = []
    if global_result["items"]:
        plots.append(Path(plot_importance(global_result["items"], output / "global_feature_importance.png")))
    plots.append(Path(plot_importance(permutation["items"], output / "permutation_importance.png",
                                      value_key="mean_importance", title="Permutation importance (macro F1 decrease)")))
    response_features = [item["feature"] for item in global_result["items"][:4]]
    plots.extend(Path(path) for path in plot_feature_response(model, X_train, response_features, output))
    files.extend(path.name for path in plots)
    if "plot" in reliability:
        files.append(Path(reliability["plot"]).name)
    if shap_result.get("available"):
        for item in shap_result.get("plots", []):
            files.append(Path(item).name)

    evaluation = metadata["final_test_results"]
    top_global = global_result["items"][:5]
    top_permutation = permutation["items"][:5]
    representative = local[0]
    representative_factors = representative["most_influential_features"][:3]
    summary = "\n".join([
        "# Phase 8 explainability and reliability results", "",
        f"Selected classifier: **{inspection['classifier']}** (`{inspection['model_name']}`).",
        f"Phase 4 untouched test metrics: accuracy {evaluation['accuracy']:.4f}; macro F1 {evaluation['macro_f1']:.4f}; weighted F1 {evaluation['weighted_f1']:.4f}.",
        f"Native global method: {global_result['method'] or 'not supported'}.",
        "", "## Top global features", "", "| Rank | Feature | Importance |", "|---:|---|---:|",
        *[f"| {item['rank']} | {item['feature']} | {item['importance']:.6f} |" for item in top_global],
        "", "## Top permutation features (validation macro F1 decrease)", "", "| Rank | Feature | Mean | SD |", "|---:|---|---:|---:|",
        *[f"| {item['rank']} | {item['feature']} | {item['mean_importance']:.6f} | {item['std_importance']:.6f} |" for item in top_permutation],
        "", f"SHAP: **{shap_result['status']}** ({shap_result['method']}).",
        f"Representative profile `{representative['profile_id']}` predicted **{representative['predicted_synthetic_career_profile']}**.",
        "Top local reference contrasts: " + ", ".join(
            f"{item['feature']} ({item['score_contrast']:+.4f})" for item in representative_factors
        ) + ".",
        f"Reliability status: {reliability['status']}; Brier {reliability.get('multiclass_brier_score_mean_sum', 'n/a')}; log loss {reliability.get('log_loss', 'n/a')}; top-label ECE {reliability.get('top_label_expected_calibration_error', 'n/a')}.",
        f"Counterfactual search status: {counterfactual['status']} for `{counterfactual_target}`.", "",
        "All results are generated from synthetic data; probability reliability does not establish real-world suitability or employability. Feature importance is not causal; counterfactuals are hypothetical model outputs. Skill coverage, recommendations, and roadmap order are separate analyses.", "",
    ])
    (output / "explainability_summary.md").write_text(summary, encoding="utf-8")
    files.append("explainability_summary.md")
    if summary_path:
        Path(summary_path).write_text(summary, encoding="utf-8")
    return {"model": inspection, "phase4_metrics": evaluation, "global_importance": global_result,
            "permutation_importance": permutation, "local_explanations": local,
            "sensitivity": sensitivity, "counterfactual": counterfactual, "reliability": reliability,
            "shap": shap_result, "uncertainty": uncertainty,
            "files": [str(output / name) for name in files]}


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--profiles", type=Path, required=True)
    parser.add_argument("--data", type=Path, default=DEFAULT_DATASET)
    parser.add_argument("--model-dir", type=Path, default=Path("models"))
    parser.add_argument("--report-dir", type=Path, default=Path("reports/explainability"))
    parser.add_argument("--counterfactual-target", choices=CAREERS, default=CAREERS[0])
    parser.add_argument("--permutation-repeats", type=int, default=10)
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--counterfactual-max-changed-features", type=int, choices=(1, 2), default=2)
    parser.add_argument("--counterfactual-step", type=int, default=10)
    parser.add_argument("--counterfactual-min", type=int, default=0)
    parser.add_argument("--counterfactual-max", type=int, default=100)
    parser.add_argument("--counterfactual-max-candidates", type=int, default=5000)
    parser.add_argument("--github-summary", type=Path)
    args = parser.parse_args()
    result = generate_reports(profiles_path=args.profiles, model_dir=args.model_dir, dataset_path=args.data,
                              report_dir=args.report_dir, counterfactual_target=args.counterfactual_target,
                              permutation_repeats=args.permutation_repeats, seed=args.seed,
                              summary_path=args.github_summary,
                              counterfactual_max_changed_features=args.counterfactual_max_changed_features,
                              counterfactual_step=args.counterfactual_step,
                              counterfactual_min=args.counterfactual_min,
                              counterfactual_max=args.counterfactual_max,
                              counterfactual_max_candidates=args.counterfactual_max_candidates)
    print(json.dumps({"selected_classifier": result["model"]["classifier"],
                      "phase4_metrics": {key: result["phase4_metrics"][key] for key in ("accuracy", "macro_f1", "weighted_f1")},
                      "shap_status": result["shap"]["status"], "report_files": result["files"]}, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
