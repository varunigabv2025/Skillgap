import pytest

from src.skillgap.recommendation_ranking import RankingWeights, combine_scores, deterministic_order


def test_default_weights_normalize_and_components_report():
    weights = RankingWeights()
    assert sum(weights.normalized().values()) == pytest.approx(1)
    score, components = combine_scores({"content_similarity": .8, "skill_gap_relevance": .6,
        "difficulty_compatibility": .4, "preference_compatibility": None}, weights)
    assert score == pytest.approx((.45*.8 + .3*.6 + .15*.4) / .9)
    assert components["preference_compatibility"] is None


@pytest.mark.parametrize("kwargs", [{"content_similarity": -1}, {"skill_gap_relevance": float("nan")},
                                      {"content_similarity": 0, "skill_gap_relevance": 0,
                                       "difficulty_compatibility": 0, "preference_compatibility": 0}])
def test_bad_weights_rejected(kwargs):
    with pytest.raises(ValueError):
        RankingWeights(**kwargs)


def test_invalid_components_and_stable_tie_breaking():
    with pytest.raises(ValueError):
        combine_scores({"content_similarity": 1.1})
    rows = [{"title": "Beta", "recommendation_id": "2", "ranking_score": .5},
            {"title": "alpha", "recommendation_id": "1", "ranking_score": .5}]
    assert [row["title"] for row in deterministic_order(rows)] == ["alpha", "Beta"]
