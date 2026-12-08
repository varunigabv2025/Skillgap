import matplotlib.pyplot as plt

from src.skillgap.recommendation_visualization import generate_recommendation_visualizations


def test_all_recommendation_visualizations_are_saved_and_figures_closed(tmp_path):
    recommendations = [{"recommendation_id": "a", "title": "Example", "ranking_score": .7,
        "difficulty": "beginner", "practice_skills": ["python"], "relevant_skills": ["python"],
        "score_components": {"content_similarity": .8, "skill_gap_relevance": .7,
                             "difficulty_compatibility": .6, "preference_compatibility": None}}]
    batch = [{"profile_id": "student", "target_career": "Data Engineer", "recommendations": recommendations}]
    metrics = {"overall": {"resource": {"personalized": {"precision_at_k": .5, "recall_at_k": .5,
        "f1_at_k": .5, "mrr": .5, "ndcg_at_k": .5, "recommendation_coverage": .5,
        "skill_gap_coverage": .5, "recommendation_diversity": .5}, "baseline": {"precision_at_k": .2,
        "recall_at_k": .2, "f1_at_k": .2, "mrr": .2, "ndcg_at_k": .2, "recommendation_coverage": .2,
        "skill_gap_coverage": .2, "recommendation_diversity": .2}}}}
    files = generate_recommendation_visualizations(batch, batch, metrics, tmp_path)
    assert len(files) == 7 and all(path.is_file() for path in files)
    assert plt.get_fignums() == []
