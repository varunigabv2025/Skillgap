import json

from src.skillgap.evaluate_roadmap import evaluate_roadmap
from src.skillgap.generate_dataset import generate_career_requirements, generate_learning_resources, generate_project_recommendations
from src.skillgap.data_validation import SKILLS
from src.skillgap.prerequisite_graph import load_prerequisite_graph
from src.skillgap.roadmap import generate_roadmap
from src.skillgap.roadmap_activities import activities_for_skill
from src.skillgap.roadmap_schema import roadmap_from_dict
from src.skillgap.skill_gap import analyze_skill_gaps


def test_beginner_mle_includes_prerequisites_and_is_json_safe():
    graph = load_prerequisite_graph()
    req = generate_career_requirements()
    resources, projects = generate_learning_resources(), generate_project_recommendations()
    profile = {"python": 20, "statistics": 25, "machine_learning": 10, "deep_learning": 5}
    roadmap = generate_roadmap(profile, "Machine Learning Engineer", graph=graph, weekly_hours=4,
                               requirements=req, resources=resources, projects=projects, student_id="beginner")
    payload = roadmap.to_dict()
    json.dumps(payload, allow_nan=False)
    task_by_skill = {task.skill: task for task in roadmap.tasks if task.task_type == "learning"}
    assert {"python", "machine_learning", "deep_learning"} <= set(task_by_skill)
    assert "python" in task_by_skill["machine_learning"].prerequisite_task_ids[0] or any(
        item.startswith("learn_") for item in task_by_skill["machine_learning"].prerequisite_task_ids)
    result = evaluate_roadmap(roadmap, graph, analyze_skill_gaps(profile, "Machine Learning Engineer", req))
    assert result["mandatory_dependency_violations"] == 0
    assert result["weekly_capacity_violations"] == 0
    assert len(roadmap_from_dict(payload).tasks) == len(roadmap.tasks)


def test_unassessed_skill_is_explicit_and_no_gap_roadmap_is_empty():
    graph = load_prerequisite_graph()
    profile = {"python": 80, "statistics": None, "machine_learning": 80, "deep_learning": None}
    roadmap = generate_roadmap(profile, "Machine Learning Engineer", graph=graph)
    assessments = [task for task in roadmap.tasks if task.task_type == "assessment"]
    assert all(task.current_assessed_proficiency is None for task in assessments)
    assert all(task.status == "assessment_required" for task in assessments)
    result = evaluate_roadmap(roadmap, graph)
    assert result["missing_prerequisite_tasks"] == []
    assert result["prerequisite_skill_coverage"] == 1.0
    met = dict.fromkeys(SKILLS, 100)
    empty = generate_roadmap(met, "Machine Learning Engineer", graph=graph)
    assert not empty.tasks


def test_no_catalog_activity_reports_limitation_without_fabrication():
    output = activities_for_skill({"resources": [], "projects": []}, "python")
    assert output["resources"] == [] and output["projects"] == []
    assert "no content was fabricated" in output["coverage_limitation"]


def test_prerequisite_is_added_when_not_a_career_requirement():
    req = generate_career_requirements()
    req = req.loc[~((req["career"] == "Machine Learning Engineer") & (req["skill"] == "python"))].copy()
    selected = req["career"] == "Machine Learning Engineer"
    req.loc[selected, "importance_weight"] /= req.loc[selected, "importance_weight"].sum()
    from src.skillgap.data_validation import SKILLS
    profile = dict.fromkeys(SKILLS, 100)
    profile.update({"python": 10, "machine_learning": 10})
    roadmap = generate_roadmap(profile, "Machine Learning Engineer", graph=load_prerequisite_graph(), requirements=req)
    python_task = next(task for task in roadmap.tasks if task.skill == "python" and task.task_type == "learning")
    assert python_task.target_proficiency >= 60
