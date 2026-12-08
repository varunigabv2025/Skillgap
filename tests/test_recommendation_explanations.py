from src.skillgap.recommendation_explanations import explain_recommendation


def test_explanation_uses_actual_components_prerequisites_duration_and_verification():
    components = {"content_similarity": .7, "skill_gap_relevance": .8,
                  "difficulty_compatibility": .5, "preference_compatibility": None}
    explanation = explain_recommendation(
        recommendation_type="resource", relevant_skills=["python"], target_career="Data Engineer",
        difficulty="intermediate", estimated_hours=4, readiness="prerequisites_required",
        score_components=components, verification_status="unverified",
        prerequisite_skills=["sql"], unassessed_prerequisites=[],
    )
    assert "python" in explanation and "4 hours" in explanation
    assert "unverified" in explanation and "sql" in explanation
    assert "0.7" in explanation and "guarantees" not in explanation


def test_noncareer_preference_is_not_misrepresented_as_career_requirement():
    text = explain_recommendation(recommendation_type="resource", relevant_skills=["web_development"],
        target_career="Data Scientist", difficulty="beginner", estimated_hours=2,
        readiness="ready_to_learn", score_components={"content_similarity": 0.0}, career_relevance=False)
    assert "stated interest" in text
    assert "not listed as an applicable" in text
