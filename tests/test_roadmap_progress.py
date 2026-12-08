import json

import pytest

from src.skillgap.adaptive_roadmap import revise_roadmap
from src.skillgap.prerequisite_graph import load_prerequisite_graph
from src.skillgap.progress_tracker import (ProgressError, load_progress, record_activity_completion,
    reassess_skill, save_progress, update_task_status)
from src.skillgap.roadmap import generate_roadmap


def test_progress_persistence_and_activity_does_not_infer_skill_mastery(tmp_path):
    graph = load_prerequisite_graph()
    profile = {"python": 20, "statistics": 25, "machine_learning": 10, "deep_learning": 5}
    roadmap = generate_roadmap(profile, "Machine Learning Engineer", graph=graph, student_id="p1")
    before = roadmap.progress_summary.get("verified_skill_scores", {}).copy()
    record_activity_completion(roadmap, "resource-1", activity_type="resource", learning_hours=2)
    assert roadmap.progress_summary.get("verified_skill_scores", {}) == before
    path = tmp_path / "progress.json"
    save_progress(roadmap, path)
    restored = load_progress(path)
    assert restored.roadmap_id == roadmap.roadmap_id
    assert json.loads(path.read_text())["progress_summary"]["activity_history"][0]["proficiency_verified"] is False


def test_invalid_completion_and_skill_reassessment_updates_task_state():
    graph = load_prerequisite_graph()
    roadmap = generate_roadmap({"python": 20, "statistics": 25, "machine_learning": 10}, "Machine Learning Engineer", graph=graph)
    with pytest.raises(ProgressError, match="updated verified assessment"):
        update_task_status(roadmap, next(t.task_id for t in roadmap.tasks if t.task_type == "learning"), "completed", skill_scores={})
    roadmap = reassess_skill(roadmap, "python", 90)
    assert next(t for t in roadmap.tasks if t.skill == "python" and t.task_type == "learning").status == "completed"
    with pytest.raises(ProgressError):
        update_task_status(roadmap, "bad", "completed")


def test_cannot_complete_dependent_task_before_prerequisite_task():
    graph = load_prerequisite_graph()
    roadmap = generate_roadmap({"python": 10, "machine_learning": 5}, "Machine Learning Engineer", graph=graph)
    dependent = next(task for task in roadmap.tasks if task.skill == "machine_learning" and task.task_type == "learning")
    with pytest.raises(ProgressError, match="prerequisites are not complete"):
        update_task_status(roadmap, dependent.task_id, "completed", skill_scores={"machine_learning": 100})


def test_adaptive_revision_preserves_completed_matching_tasks():
    graph = load_prerequisite_graph()
    profile = {"python": 20, "statistics": 25, "machine_learning": 10, "deep_learning": 5}
    before = generate_roadmap(profile, "Machine Learning Engineer", graph=graph, student_id="beginner")
    before.tasks[0].status = "completed"
    updated = dict(profile, python=90)
    after = revise_roadmap(before, updated, before.target_career, reason="updated assessment", graph=graph, weekly_hours=4)
    assert after.revisions[-1]["reason"] == "updated assessment"
    assert before.tasks[0].task_id in after.progress_summary["preserved_completed_task_ids"]
    assert before.tasks[0].task_id in {task["task_id"] for task in after.progress_summary["archived_completed_tasks"]}
    assert before.tasks[0].task_id in {task["task_id"] for task in after.progress_summary["archived_completed_tasks"]}
