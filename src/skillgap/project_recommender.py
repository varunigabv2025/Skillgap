"""Personalized project matching with career, gap, difficulty, and readiness signals."""

from __future__ import annotations

from math import isfinite
from numbers import Real
from typing import Any

import numpy as np
import pandas as pd

from .analysis_schema import CareerSkillGapAnalysis, validate_skill_profile
from .data_validation import DIFFICULTIES
from .feature_vectors import project_skill_vector, student_gap_vector
from .recommendation_explanations import explain_recommendation
from .recommendation_ranking import RankingWeights, combine_scores, deterministic_order
from .resource_recommender import ReadinessPolicy
from .project_loader import load_projects
from .similarity import batch_cosine_similarity


def _names(value: str) -> list[str]:
    return [item.strip() for item in value.split(";") if item.strip().casefold() not in {"none", "no prerequisites", ""}]


def recommend_projects(
    profile: dict[str, Any],
    analysis: CareerSkillGapAnalysis,
    projects: pd.DataFrame | str | None = None,
    *,
    top_k: int = 5,
    max_hours: float | None = None,
    difficulty: str | None = None,
    preferred_skills: tuple[str, ...] = (),
    ranking_weights: RankingWeights = RankingWeights(),
    readiness_policy: ReadinessPolicy = ReadinessPolicy(),
    requirements: pd.DataFrame | None = None,
) -> list[dict[str, Any]]:
    """Recommend career-relevant projects matching assessed gaps and interests."""
    if isinstance(top_k, bool) or not isinstance(top_k, int) or top_k < 0:
        raise ValueError("top_k must be a non-negative integer")
    if max_hours is not None and (isinstance(max_hours, bool) or not isinstance(max_hours, Real) or not isfinite(float(max_hours)) or max_hours <= 0):
        raise ValueError("max_hours must be positive and finite")
    if difficulty is not None and difficulty not in DIFFICULTIES:
        raise ValueError(f"unsupported difficulty: {difficulty}")
    profile_values = validate_skill_profile(profile)
    if any(skill not in profile_values for skill in preferred_skills):
        raise ValueError("preferred_skills contains an unsupported skill")
    catalog = load_projects() if projects is None else load_projects(projects)
    career = analysis.target_career
    gaps = {item.skill: float(item.weighted_gap) for item in analysis.skill_analysis
            if item.weighted_gap is not None and item.current_proficiency is not None and item.weighted_gap > 0}
    interests = set(preferred_skills)
    if not gaps and not interests:
        return []
    eligible = []
    for row in catalog.itertuples(index=False):
        careers = set(_names(row.relevant_careers))
        skills = _names(row.skills)
        if career not in careers or not (set(skills) & (set(gaps) | interests)):
            continue
        if difficulty is not None and row.difficulty != difficulty:
            continue
        if max_hours is not None and float(row.estimated_hours) > max_hours:
            continue
        eligible.append((row, skills))
    if not eligible or top_k == 0:
        return []
    query = student_gap_vector(analysis, requirements=requirements)
    matrix = np.vstack([project_skill_vector(skills, career=career, requirements=requirements) for _, skills in eligible])
    similarities = batch_cosine_similarity(query, matrix)
    gap_total = sum(gaps.values())
    output = []
    for (row, skills), similarity in zip(eligible, similarities, strict=True):
        relevant = sorted(set(skills) & set(gaps))
        relevant_or_interest = sorted(set(skills) & (set(gaps) | interests))
        prerequisites = _names(row.prerequisites)
        unassessed = sorted(skill for skill in prerequisites if profile_values[skill] is None)
        unmet = sorted(skill for skill in prerequisites if profile_values[skill] is not None and profile_values[skill] < readiness_policy.prerequisite_min_proficiency)
        project_unassessed = sorted(skill for skill in skills if profile_values[skill] is None)
        unassessed = sorted(set(unassessed) | set(project_unassessed))
        difficulty_floor = readiness_policy.difficulty_minimums[row.difficulty]
        under_level = sorted(skill for skill in skills if profile_values[skill] is not None and profile_values[skill] < difficulty_floor)
        if unassessed:
            readiness = "assessment_required"
        elif unmet or under_level:
            readiness = "stretch_project"
        else:
            readiness = "ready_to_attempt"
        relevance = sum(gaps.get(skill, 0.0) for skill in relevant) / gap_total if gap_total else (1.0 if relevant_or_interest else 0.0)
        assessed = [profile_values[skill] for skill in skills if profile_values[skill] is not None]
        difficulty_score = (sum(1.0 if value >= difficulty_floor else value / difficulty_floor if difficulty_floor else 1.0 for value in assessed) / len(assessed)) if assessed else 0.0
        components = {
            "content_similarity": float(similarity),
            "skill_gap_relevance": min(1.0, relevance),
            "difficulty_compatibility": min(1.0, max(0.0, difficulty_score)),
            "preference_compatibility": (len(set(skills) & interests) / len(interests)) if interests else None,
        }
        ranking_score, components = combine_scores(components, ranking_weights)
        explanation = explain_recommendation(
            recommendation_type="project", relevant_skills=relevant_or_interest,
            target_career=career, difficulty=row.difficulty, estimated_hours=float(row.estimated_hours),
            readiness=readiness, score_components=components,
            prerequisite_skills=unmet, unassessed_prerequisites=unassessed,
            difficulty_skills_to_strengthen=under_level,
        )
        output.append({
            "recommendation_id": str(row.project_id), "title": str(row.title), "recommendation_type": "project",
            "target_career": career, "relevant_skills": relevant_or_interest, "practice_skills": relevant_or_interest,
            "career_relevance": True, "ranking_score": ranking_score, "score_components": components,
            "difficulty": str(row.difficulty), "estimated_hours": float(row.estimated_hours),
            "prerequisite_readiness": readiness, "prerequisite_skills": prerequisites,
            "unmet_prerequisite_skills": unmet, "unassessed_prerequisite_skills": unassessed,
            "difficulty_skills_to_strengthen": under_level,
            "description": str(row.description), "explanation": explanation,
            "limitations": list(analysis.limitations) + ["Project completion is not proof of skill mastery."],
        })
    return deterministic_order(output)[:top_k]
