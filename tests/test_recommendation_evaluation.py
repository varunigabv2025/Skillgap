import pytest
import pandas as pd

from src.skillgap.evaluate_recommendations import ranking_metrics, run_recommendation_evaluation
from src.skillgap.generate_dataset import generate_all_datasets


def test_manual_precision_recall_f1_mrr_ndcg_case():
    ranked = [{"recommendation_id": "1", "relevant_skills": ["python"]},
              {"recommendation_id": "2", "relevant_skills": ["sql"]},
              {"recommendation_id": "3", "relevant_skills": ["python", "sql"]}]
    result = ranking_metrics(ranked, {"python", "sql"}, 2, candidate_count=4, gap_skills={"python", "sql"})
    assert result["precision_at_k"] == pytest.approx(1)
    assert result["recall_at_k"] == pytest.approx(1)
    assert result["f1_at_k"] == pytest.approx(1)
    assert result["mrr"] == pytest.approx(1)
    assert result["ndcg_at_k"] == pytest.approx(1)
    assert result["recommendation_coverage"] == pytest.approx(.5)
    assert result["skill_gap_coverage"] == pytest.approx(1)


def test_empty_relevance_and_insufficient_recommendations_are_defined():
    result = ranking_metrics([], set(), 5)
    assert result["precision_at_k"] == result["recall_at_k"] == result["mrr"] == 0
    one = ranking_metrics([{"recommendation_id": "a", "relevant_skills": ["python"]}], {"python", "sql"}, 5)
    assert one["precision_at_k"] == pytest.approx(.2)
    assert one["recall_at_k"] == pytest.approx(.5)


def test_ndcg_is_bounded_for_multiple_recommendations_covering_same_judgment():
    ranked = [{"recommendation_id": str(i), "relevant_skills": ["python"]} for i in range(5)]
    result = ranking_metrics(ranked, {"python"}, 5)
    assert result["ndcg_at_k"] == pytest.approx(1)


def test_full_evaluation_generates_reports_from_real_recommendations(tmp_path):
    raw = tmp_path / "raw"
    generate_all_datasets(raw, students_per_career=3, seed=42)
    output = tmp_path / "reports"
    result = run_recommendation_evaluation(
        resources_path=raw / "resources.csv", projects_path=raw / "projects.csv",
        requirements_path=raw / "career_skills.csv", report_dir=output, visualize=False,
    )
    assert len(result["examples"]) == 8 * 4
    assert (output / "resource_recommendations.json").is_file()
    assert (output / "project_recommendations.json").is_file()
    assert (output / "recommendation_metrics.json").is_file()
    assert (output / "recommendation_comparison.csv").is_file()
    comparison = pd.read_csv(output / "recommendation_comparison.csv")
    assert "baseline_resource_ids" in comparison and "baseline_project_ids" in comparison
    assert (output / "recommendation_summary.md").is_file()
