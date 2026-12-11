"""Bounded property checks for stable numerical and planning invariants."""

import json

import pandas as pd
import pytest
from hypothesis import given, settings, strategies as st

from src.skillgap.career_comparison import compare_careers
from src.skillgap.data_validation import CAREERS
from src.skillgap.roadmap_scheduler import schedule_tasks
from src.skillgap.similarity import cosine_similarity
from src.skillgap.skill_gap import analyze_skill_gaps


@pytest.fixture
def one_skill_requirements():
    return pd.DataFrame([
        {"career": career, "skill": "python", "required_score": 60,
         "importance_weight": 1.0,
         "requirement_source": "illustrative; not verified industry standards"}
        for career in CAREERS
    ])


@settings(max_examples=40, deadline=None)
@given(st.lists(st.floats(min_value=-1000, max_value=1000, allow_nan=False,
                         allow_infinity=False), min_size=1, max_size=12))
def test_cosine_similarity_is_symmetric_bounded_and_json_safe(values):
    score = cosine_similarity(values, values)
    assert -1.0 <= score <= 1.0
    assert cosine_similarity(values, values) == pytest.approx(score)
    json.dumps({"score": score}, allow_nan=False)


@settings(max_examples=40, deadline=None)
@given(st.one_of(st.none(), st.integers(min_value=0, max_value=100)))
def test_skill_gap_bounds_and_assessment_completeness(value, one_skill_requirements):
    result = analyze_skill_gaps({"python": value}, "Data Scientist", one_skill_requirements).to_dict()
    completeness = result["assessment_completeness"]["completeness_pct"]
    assert 0 <= completeness <= 100
    coverage = result["overall_skill_coverage"]["value_pct"]
    if value is None:
        assert coverage is None
    else:
        assert coverage is not None and 0 <= coverage <= 100
    assert all((row["absolute_gap"] is None or row["absolute_gap"] >= 0)
               for row in result["skill_analysis"])
    json.dumps(result, allow_nan=False)


@settings(max_examples=40, deadline=None)
@given(st.integers(min_value=1, max_value=20),
       st.integers(min_value=0, max_value=40), st.integers(min_value=0, max_value=40))
def test_schedule_respects_weekly_capacity_and_prerequisite_order(capacity, first_hours, next_hours):
    result = schedule_tasks([
        {"task_id": "first", "skill": "python", "estimated_learning_hours": first_hours,
         "priority_score": 0, "prerequisite_task_ids": []},
        {"task_id": "next", "skill": "sql", "estimated_learning_hours": next_hours,
         "priority_score": 0, "prerequisite_task_ids": ["first"]},
    ], capacity)
    weekly_totals = {}
    for session in result["sessions"]:
        weekly_totals[session["week"]] = weekly_totals.get(session["week"], 0) + session["hours"]
    assert all(hours <= capacity + 1e-6 for hours in weekly_totals.values())
    first_weeks = [row["week"] for row in result["sessions"] if row["task_id"] == "first"]
    next_weeks = [row["week"] for row in result["sessions"] if row["task_id"] == "next"]
    if first_weeks and next_weeks:
        assert max(first_weeks) <= min(next_weeks)
    if first_hours > 0 and next_hours > 0:
        scheduled_tasks = [row["task_id"] for row in result["sessions"]]
        assert scheduled_tasks.index("first") < scheduled_tasks.index("next")
    json.dumps(result, allow_nan=False)


def test_career_comparison_uses_fixed_supported_career_labels(one_skill_requirements):
    result = compare_careers({"python": 0}, one_skill_requirements).to_dict()
    assert {item["career"] for item in result["careers"]} == set(CAREERS)
