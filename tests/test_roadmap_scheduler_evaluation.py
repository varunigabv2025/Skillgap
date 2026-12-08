from datetime import date, timedelta

import networkx as nx
import pytest

from src.skillgap.evaluate_roadmap import evaluate_roadmap
from src.skillgap.prerequisite_graph import load_prerequisite_graph
from src.skillgap.roadmap import generate_roadmap
from src.skillgap.roadmap_scheduler import schedule_tasks


def test_scheduler_splits_long_tasks_and_reports_unknown_durations():
    tasks = [{"task_id": "a", "skill": "python", "estimated_learning_hours": 11, "priority_score": 1, "prerequisite_task_ids": []},
             {"task_id": "b", "skill": "sql", "estimated_learning_hours": None, "priority_score": 2, "prerequisite_task_ids": ["a"]}]
    result = schedule_tasks(tasks, 4)
    assert max(sum(row["hours"] for row in result["sessions"] if row["week"] == week) for week in (1, 2, 3)) <= 4
    assert len([row for row in result["sessions"] if row["task_id"] == "a"]) == 3
    assert result["unscheduled_tasks"][0]["task_id"] == "b"


def test_generated_roadmap_has_zero_mandatory_violations_and_baseline_is_measured():
    graph = load_prerequisite_graph()
    profile = {"python": 20, "statistics": 10, "machine_learning": 5, "deep_learning": 0}
    roadmap = generate_roadmap(profile, "Machine Learning Engineer", graph=graph, weekly_hours=3)
    result = evaluate_roadmap(roadmap, graph)
    assert result["mandatory_dependency_violations"] == 0
    assert "mandatory_dependency_violations" in result["baseline"]


def test_infeasible_completion_target_is_reported():
    roadmap = generate_roadmap({"python": 10, "machine_learning": 5}, "Machine Learning Engineer", graph=load_prerequisite_graph(), weekly_hours=2)
    result = schedule_tasks([task.to_dict() for task in roadmap.tasks], 2, target_date=date.today() + timedelta(days=1))
    assert result["target_date_feasible"] is False


def test_scheduler_rejects_invalid_duration():
    with pytest.raises(ValueError, match="invalid estimated duration"):
        schedule_tasks([{"task_id": "bad", "skill": "python", "estimated_learning_hours": float("nan"), "prerequisite_task_ids": []}], 2)
