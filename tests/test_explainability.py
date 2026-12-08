"""Deterministic unit tests for Phase 8 explanation utilities."""

from __future__ import annotations

import json
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pandas as pd
import pytest

from src.skillgap.counterfactual import search_counterfactual
from src.skillgap.data_validation import CAREERS, SKILLS
from src.skillgap.explainability_visualization import plot_importance
from src.skillgap.feature_importance import extract_global_importance
from src.skillgap.feature_response import plot_feature_response
from src.skillgap.local_explanations import explain_profile
from src.skillgap.model_inspection import inspect_model
from src.skillgap.model_persistence import save_model
from src.skillgap.model_reliability import _ece
from src.skillgap.model_registry import build_classifier
from src.skillgap.permutation_importance import manual_permutation_importance
from src.skillgap.prediction_uncertainty import assess_prediction
from src.skillgap.sensitivity_analysis import analyze_sensitivity
from src.skillgap.shap_explainer import explain_with_shap


@pytest.fixture()
def fitted_model() -> tuple[object, pd.DataFrame, pd.Series]:
    rows, labels = [], []
    for class_index, career in enumerate(CAREERS):
        for offset in range(8):
            rows.append({skill: float((class_index * 21 + i * 3 + offset * 2) % 101)
                         for i, skill in enumerate(SKILLS)})
            labels.append(career)
    frame = pd.DataFrame(rows, columns=SKILLS)
    target = pd.Series(labels)
    model = build_classifier("logistic_regression").fit(frame, target)
    return model, frame, target


def test_native_global_importance_is_named_and_serializable(fitted_model):
    model, _, _ = fitted_model
    importance = extract_global_importance(model)
    assert importance["supported"]
    assert importance["method"] == "mean absolute linear coefficient magnitude"
    assert len(importance["items"]) == len(SKILLS)
    assert set(importance["class_specific"]) == set(CAREERS)
    json.dumps(importance, allow_nan=False)


def test_tree_native_importance_is_distinguished(fitted_model):
    _, frame, target = fitted_model
    tree = build_classifier("decision_tree").fit(frame, target)
    result = extract_global_importance(tree)
    assert result["method"] == "impurity-based feature_importances_"
    assert len(result["items"]) == len(SKILLS)


def test_manual_permutation_repeats_are_reproducible(fitted_model):
    model, frame, target = fitted_model
    first = manual_permutation_importance(model, frame, target, repeats=3, seed=17)
    second = manual_permutation_importance(model, frame, target, repeats=3, seed=17)
    assert first == second
    assert len(first["items"]) == len(SKILLS)


def test_sensitivity_clips_values_and_skips_missing(fitted_model):
    model, _, _ = fitted_model
    profile = {skill: 50.0 for skill in SKILLS}
    profile[SKILLS[0]] = 0.0
    profile[SKILLS[1]] = None
    result = analyze_sensitivity(model, profile)
    assert SKILLS[1] in result["missing_features_not_perturbed"]
    assert all(0 <= row["resulting_score"] <= 100 for row in result["feature_changes"])
    assert not any(row["feature"] == SKILLS[1] for row in result["feature_changes"])


def test_counterfactual_validates_target_and_bounds(fitted_model):
    model, _, _ = fitted_model
    profile = {skill: 50 for skill in SKILLS}
    result = search_counterfactual(model, profile, CAREERS[0], max_candidates=15, step=20)
    assert result["evaluated_candidates"] <= 15
    assert result["status"] in {"found", "no_result"}
    with pytest.raises(ValueError, match="target_career"):
        search_counterfactual(model, profile, "Unsupported Career")
    with pytest.raises(ValueError, match="bounds"):
        search_counterfactual(model, profile, CAREERS[0], score_min=70, score_max=20)


def test_counterfactual_returns_explicit_no_result():
    fixed = SimpleNamespace(feature_names_in_=np.asarray(SKILLS),
                            named_steps={"classifier": SimpleNamespace(classes_=np.asarray(CAREERS))})
    fixed.predict = lambda frame: np.asarray([CAREERS[0]] * len(frame))
    fixed.predict_proba = lambda frame: np.tile([0.25, 0.25, 0.25, 0.25], (len(frame), 1))
    result = search_counterfactual(fixed, {skill: 50 for skill in SKILLS}, CAREERS[1], max_candidates=5)
    assert result["status"] == "no_result"
    assert result["candidate"] is None


def test_probability_ece_simple_case():
    assert _ece(np.array([0.5, 0.5]), np.array([1.0, 0.0]), bins=2) == pytest.approx(0.0)
    assert _ece(np.array([0.9, 0.9]), np.array([1.0, 0.0]), bins=2) == pytest.approx(0.4)


def test_uncertainty_separates_insufficient_and_invalid_inputs(fitted_model):
    model, frame, _ = fitted_model
    insufficient = assess_prediction(model, {SKILLS[0]: 20, SKILLS[1]: None, **{s: None for s in SKILLS[2:]}}, frame)
    assert insufficient["status"] == "insufficient_information"
    invalid = assess_prediction(model, {**{s: 50 for s in SKILLS}, SKILLS[0]: 101}, frame)
    assert invalid["status"] == "invalid_input"
    boolean = assess_prediction(model, {**{s: 50 for s in SKILLS}, SKILLS[0]: True}, frame)
    assert boolean["status"] == "invalid_input"


def test_local_explanation_keeps_missing_features_visible(fitted_model):
    model, frame, _ = fitted_model
    profile = {skill: 50 for skill in SKILLS}
    profile[SKILLS[-1]] = None
    result = explain_profile(model, profile, frame, list(CAREERS))
    assert result["missing_or_imputed_features"] == [SKILLS[-1]]
    assert result["predicted_synthetic_career_profile"] in CAREERS
    assert max(result["alternative_class_scores"], key=result["alternative_class_scores"].get) == result["predicted_synthetic_career_profile"]
    json.dumps(result, allow_nan=False)


def test_shap_execution_or_explicit_fallback(fitted_model, tmp_path):
    model, frame, _ = fitted_model
    result = explain_with_shap(model, frame, frame.iloc[:1], list(CAREERS), output_dir=tmp_path)
    if result["available"]:
        assert result["status"] == "executed"
        assert np.isfinite(result["max_additivity_error"])
        assert result["additivity_verified"] == (result["max_additivity_error"] < 1e-5)
        assert len(result["local_values"][0]) == len(CAREERS)
    else:
        assert result["status"] in {"SHAP unavailable", "SHAP execution failed"}


def test_visualizations_write_real_files(fitted_model, tmp_path):
    model, frame, _ = fitted_model
    values = extract_global_importance(model)["items"]
    importance_path = Path(plot_importance(values, tmp_path / "importance.png"))
    assert importance_path.name == "importance.png"
    files = plot_feature_response(model, frame.iloc[:12], [SKILLS[0]], tmp_path)
    assert files and all(__import__("pathlib").Path(path).is_file() for path in files)


def test_model_inspection_loads_trusted_artifact(fitted_model, tmp_path):
    model, _, _ = fitted_model
    metadata = {
        "model_name": "logistic_regression", "model_version": "test",
        "training_timestamp_utc": "2026-01-01T00:00:00+00:00", "feature_names": list(SKILLS),
        "career_labels": list(CAREERS), "training_dataset_size": 32,
        "dataset_sha256": "0" * 64, "random_seed": 42,
        "selected_hyperparameters": {}, "cross_validation_results": {}, "final_test_results": {},
        "python_version": "3.12", "dependency_versions": {}, "synthetic_data_limitations": "test only",
    }
    save_model(model, metadata, tmp_path)
    result = inspect_model(tmp_path)
    assert result["classifier"] == "LogisticRegression"
    assert result["feature_order_matches_schema"]
    assert result["supports_predict_proba"]
