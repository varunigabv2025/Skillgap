"""Regressions for the selected artifact and stable intelligence output contracts."""

import json
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from src.skillgap.career_requirements import load_career_requirements
from src.skillgap.data_validation import CAREERS, SKILLS
from src.skillgap.local_explanations import explain_profile
from src.skillgap.model_persistence import load_model
from src.skillgap.predict import validate_profile
from src.skillgap.prerequisite_graph import load_prerequisite_graph
from src.skillgap.recommendation import recommend_for_career
from src.skillgap.roadmap import generate_roadmap
from src.skillgap.skill_gap import analyze_skill_gaps


ROOT = Path(__file__).resolve().parents[1]
MODEL_DIR = ROOT / "models"
pytestmark = pytest.mark.skipif(
    not (MODEL_DIR / "career_classifier.joblib").exists(),
    reason="selected Phase 4 model artifact is not present in this test environment",
)


def test_selected_model_metadata_feature_order_and_reproducible_predictions():
    model, metadata = load_model(MODEL_DIR)
    assert tuple(metadata["feature_names"]) == tuple(SKILLS)
    assert list(model.feature_names_in_) == list(SKILLS)
    assert metadata["career_labels"] == list(CAREERS)

    profile = {skill: (index * 13) % 101 if index % 4 else None for index, skill in enumerate(SKILLS)}
    clean = validate_profile(profile)
    frame = pd.DataFrame([clean, clean], columns=list(SKILLS))
    batch = model.predict(frame)
    first = model.predict(pd.DataFrame([clean], columns=list(SKILLS)))[0]
    second = model.predict(pd.DataFrame([clean], columns=list(SKILLS)))[0]
    assert str(batch[0]) == str(batch[1]) == str(first) == str(second)
    assert str(first) in set(metadata["career_labels"])

    if callable(getattr(model, "predict_proba", None)):
        probabilities = np.asarray(model.predict_proba(frame), dtype=float)
        assert np.isfinite(probabilities).all()
        assert ((probabilities >= 0) & (probabilities <= 1)).all()
        assert np.allclose(probabilities.sum(axis=1), 1.0)


def test_skill_gaps_and_recommendation_order_are_deterministic():
    profile = {skill: (index * 9) % 101 if index % 3 else None for index, skill in enumerate(SKILLS)}
    requirements = load_career_requirements(ROOT / "data/raw/career_skills.csv")
    resources = ROOT / "data/raw/resources.csv"
    projects = ROOT / "data/raw/projects.csv"
    first = analyze_skill_gaps(profile, CAREERS[0], requirements).to_dict()
    second = analyze_skill_gaps(profile, CAREERS[0], requirements).to_dict()
    assert first == second
    json.dumps(first, allow_nan=False)

    one = recommend_for_career(profile, CAREERS[0], requirements=requirements,
                               resources=resources, projects=projects).to_dict()
    two = recommend_for_career(profile, CAREERS[0], requirements=requirements,
                               resources=resources, projects=projects).to_dict()
    first_ids = ([item["recommendation_id"] for item in one["resources"]],
                 [item["recommendation_id"] for item in one["projects"]])
    second_ids = ([item["recommendation_id"] for item in two["resources"]],
                  [item["recommendation_id"] for item in two["projects"]])
    assert first_ids == second_ids


def test_roadmap_remains_json_safe_capacity_bounded_and_dependency_ordered():
    profile = {skill: 20 if index % 3 == 0 else None for index, skill in enumerate(SKILLS)}
    roadmap = generate_roadmap(profile, CAREERS[0], graph=load_prerequisite_graph(), weekly_hours=4)
    result = roadmap.to_dict()
    json.dumps(result, allow_nan=False)
    totals = {}
    for entry in result["weekly_schedule"]["sessions"]:
        totals[entry["week"]] = totals.get(entry["week"], 0) + entry["hours"]
    assert all(hours <= 4 + 1e-6 for hours in totals.values())
    weeks_by_task = {}
    for entry in result["weekly_schedule"]["sessions"]:
        weeks_by_task.setdefault(entry["task_id"], []).append(entry["week"])
    for task in result["tasks"]:
        for prerequisite in task.get("prerequisite_task_ids", []):
            if prerequisite in weeks_by_task and task["task_id"] in weeks_by_task:
                assert max(weeks_by_task[prerequisite]) <= min(weeks_by_task[task["task_id"]])


def test_explanation_identifies_its_method_and_reports_missing_features():
    model, metadata = load_model(MODEL_DIR)
    background_path = ROOT / "data/raw/students.csv"
    background = pd.read_csv(background_path).drop(
        columns=["student_id", "career", "is_synthetic"], errors="ignore").loc[:, list(SKILLS)
    ].head(50)
    profile = {skill: (50 if index % 2 else None) for index, skill in enumerate(SKILLS)}
    result = explain_profile(model, profile, background, metadata["career_labels"])
    assert result["explanation_method"] == "leave-one-feature median-reference probability contrast"
    assert set(result["missing_or_imputed_features"]) == {
        skill for skill, value in profile.items() if value is None
    }
    json.dumps(result, allow_nan=False)
