import json

from src.skillgap.career_requirements import validate_requirements_frame
from src.skillgap.generate_dataset import generate_career_requirements, generate_learning_resources, generate_project_recommendations
from src.skillgap.recommendation import batch_recommendations, recommend_combined, recommend_for_skill
from src.skillgap.resource_recommender import ResourcePreferences


def test_unified_and_batch_service_are_json_serializable():
    requirements = validate_requirements_frame(generate_career_requirements())
    profile = {"python": 25, "machine_learning": 15, "statistics": 20}
    result = recommend_combined(profile, "Machine Learning Engineer", requirements=requirements,
        resources=generate_learning_resources(), projects=generate_project_recommendations(), top_k=2,
        preferences=ResourcePreferences(max_recommendations=10))
    assert result["target_career"] == "Machine Learning Engineer"
    assert len(result["resources"]) <= 2 and len(result["projects"]) <= 2
    assert result["resources"][0]["score_components"]
    assert set(result["resource_groups"]) == {"ready_to_learn", "prerequisites_required", "assessment_required"}
    assert set(result["project_groups"]) == {"ready_to_attempt", "stretch_project", "assessment_required"}
    json.dumps(result, allow_nan=False)
    specific = recommend_for_skill(profile, "Machine Learning Engineer", "machine_learning",
        requirements=requirements, resources=generate_learning_resources(), projects=generate_project_recommendations())
    assert all("machine_learning" in item["relevant_skills"] for item in specific["resources"])
    batch = batch_recommendations([{"profile_id": "demo", **profile}], careers=("Machine Learning Engineer",),
        requirements=requirements, resources=generate_learning_resources(), projects=generate_project_recommendations(), top_k=1)
    assert batch[0]["profile_id"] == "demo"
