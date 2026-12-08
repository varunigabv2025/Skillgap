import json

import pytest

from src.skillgap.career_requirements import validate_requirements_frame
from src.skillgap.generate_dataset import generate_career_requirements, generate_learning_resources, generate_project_recommendations
from src.skillgap.project_recommender import recommend_projects
from src.skillgap.resource_recommender import ReadinessPolicy, ResourcePreferences, recommend_resources
from src.skillgap.skill_gap import analyze_skill_gaps


@pytest.fixture
def catalogs():
    return (validate_requirements_frame(generate_career_requirements()), generate_learning_resources(), generate_project_recommendations())


def test_resources_are_personalized_and_prerequisites_never_assumed(catalogs):
    req, resources, _ = catalogs
    profile = {"python": 10, "statistics": 10, "machine_learning": None, "deep_learning": 0}
    analysis = analyze_skill_gaps(profile, "Machine Learning Engineer", req)
    rows = recommend_resources(profile, analysis, resources, requirements=req, preferences=ResourcePreferences(max_recommendations=20))
    assert rows
    assert len({item["recommendation_id"] for item in rows}) == len(rows)
    advanced = next(item for item in rows if item["title"] == "Getting Started with Distributed Data Parallel")
    assert advanced["prerequisite_readiness"] == "assessment_required"
    assert "cloud_computing" in advanced["unassessed_prerequisite_skills"]
    assert advanced["score_components"]["content_similarity"] >= 0
    json.dumps(rows, allow_nan=False)


def test_resource_preferences_filters_and_empty_no_gap(catalogs):
    req, resources, _ = catalogs
    profile = {row.skill: row.required_score for row in req.query("career == 'Data Scientist'").itertuples(index=False)}
    analysis = analyze_skill_gaps(profile, "Data Scientist", req)
    assert recommend_resources(profile, analysis, resources, requirements=req) == []
    gaps_profile = {"python": 10, "machine_learning": 10, "statistics": 10}
    gaps = analyze_skill_gaps(gaps_profile, "Data Scientist", req)
    filtered = recommend_resources(gaps_profile, gaps, resources, requirements=req,
        preferences=ResourcePreferences(resource_type="tutorial", difficulty="beginner", available_hours=9, max_recommendations=10))
    assert filtered
    assert all(x["difficulty"] == "beginner" and x["estimated_hours"] <= 9 and x["recommendation_type"] == "resource" for x in filtered)
    assert recommend_resources(gaps_profile, gaps, resources, requirements=req,
        preferences=ResourcePreferences(available_hours=1)) == []


def test_project_recommendations_are_career_filtered_and_explain_practice(catalogs):
    req, _, projects = catalogs
    profile = {"python": 15, "sql": 15, "database_management": None, "cloud_computing": 20}
    analysis = analyze_skill_gaps(profile, "Data Engineer", req)
    rows = recommend_projects(profile, analysis, projects, top_k=10, requirements=req)
    assert rows
    assert all(row["target_career"] == "Data Engineer" for row in rows)
    assert all(row["practice_skills"] for row in rows)
    assert any(row["prerequisite_readiness"] == "assessment_required" for row in rows)
    assert len(rows) <= 10
    json.dumps(rows, allow_nan=False)


def test_project_preference_filters_and_no_gaps(catalogs):
    req, _, projects = catalogs
    profile = {row.skill: row.required_score for row in req.query("career == 'Backend Developer'").itertuples(index=False)}
    analysis = analyze_skill_gaps(profile, "Backend Developer", req)
    assert recommend_projects(profile, analysis, projects, requirements=req) == []
    profile["web_development"] = 0
    analysis = analyze_skill_gaps(profile, "Backend Developer", req)
    rows = recommend_projects(profile, analysis, projects, difficulty="beginner", max_hours=10, requirements=req)
    assert all(row["difficulty"] == "beginner" and row["estimated_hours"] <= 10 for row in rows)


def test_recommendation_order_changes_with_the_assessed_gap(catalogs):
    req, resources, _ = catalogs
    sql_profile = {"sql": 0}
    cloud_profile = {"cloud_computing": 0}
    sql_result = recommend_resources(sql_profile, analyze_skill_gaps(sql_profile, "Data Engineer", req),
        resources, requirements=req)
    cloud_result = recommend_resources(cloud_profile, analyze_skill_gaps(cloud_profile, "Data Engineer", req),
        resources, requirements=req)
    assert sql_result and cloud_result
    assert sql_result[0]["recommendation_id"] != cloud_result[0]["recommendation_id"]


def test_readiness_configuration_and_preferences_validation():
    with pytest.raises(ValueError):
        ReadinessPolicy(prerequisite_min_proficiency=101)
    with pytest.raises(ValueError):
        ResourcePreferences(max_recommendations=1.5)
    with pytest.raises(ValueError):
        ResourcePreferences(preferred_skills=("unknown",))
