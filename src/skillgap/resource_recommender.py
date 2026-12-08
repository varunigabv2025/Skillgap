"""Content-based recommendations from Phase 2 resources and Phase 5 gaps."""

from __future__ import annotations

from dataclasses import dataclass, field
from math import isfinite
from numbers import Real
from typing import Any

import numpy as np
import pandas as pd

from .analysis_schema import CareerSkillGapAnalysis, validate_skill_profile
from .data_validation import DIFFICULTIES, SKILLS
from .feature_vectors import resource_skill_vector, student_gap_vector
from .recommendation_explanations import explain_recommendation
from .recommendation_ranking import RankingWeights, combine_scores, deterministic_order
from .resource_loader import load_resources
from .similarity import batch_cosine_similarity

DIFFICULTY_MINIMUMS = {"beginner": 0.0, "intermediate": 50.0, "advanced": 70.0}


@dataclass(frozen=True)
class ReadinessPolicy:
    prerequisite_min_proficiency: float = 60.0
    difficulty_minimums: dict[str, float] = field(default_factory=lambda: DIFFICULTY_MINIMUMS.copy())

    def __post_init__(self) -> None:
        if isinstance(self.prerequisite_min_proficiency, bool) or not isinstance(self.prerequisite_min_proficiency, Real) or not isfinite(float(self.prerequisite_min_proficiency)) or not 0 <= self.prerequisite_min_proficiency <= 100:
            raise ValueError("prerequisite threshold must be a finite score in [0, 100]")
        if set(self.difficulty_minimums) != set(DIFFICULTIES):
            raise ValueError("difficulty_minimums must define beginner, intermediate, and advanced")
        if any(isinstance(value, bool) or not isinstance(value, Real) or not isfinite(float(value)) or not 0 <= value <= 100 for value in self.difficulty_minimums.values()):
            raise ValueError("difficulty minimums must be finite scores in [0, 100]")


@dataclass(frozen=True)
class ResourcePreferences:
    resource_type: str | None = None
    difficulty: str | None = None
    available_hours: float | None = None
    preferred_skills: tuple[str, ...] = ()
    max_recommendations: int = 5

    def __post_init__(self) -> None:
        if self.resource_type is not None and (not isinstance(self.resource_type, str) or not self.resource_type.strip()):
            raise ValueError("resource_type must be a non-empty string")
        if self.difficulty is not None and self.difficulty not in DIFFICULTIES:
            raise ValueError(f"unsupported difficulty: {self.difficulty}")
        if self.available_hours is not None and (isinstance(self.available_hours, bool) or not isinstance(self.available_hours, Real) or not isfinite(float(self.available_hours)) or self.available_hours <= 0):
            raise ValueError("available_hours must be positive and finite")
        if any(skill not in SKILLS for skill in self.preferred_skills):
            raise ValueError("preferred_skills contains an unsupported skill")
        if isinstance(self.max_recommendations, bool) or not isinstance(self.max_recommendations, int) or self.max_recommendations < 0:
            raise ValueError("max_recommendations must be a non-negative integer")


def _gap_weights(analysis: CareerSkillGapAnalysis) -> dict[str, float]:
    return {item.skill: float(item.weighted_gap) for item in analysis.skill_analysis
            if item.weighted_gap is not None and item.current_proficiency is not None and item.weighted_gap > 0}


def recommend_resources(
    profile: dict[str, Any],
    analysis: CareerSkillGapAnalysis,
    resources: pd.DataFrame | str | None = None,
    *,
    preferences: ResourcePreferences | None = None,
    ranking_weights: RankingWeights = RankingWeights(),
    readiness_policy: ReadinessPolicy = ReadinessPolicy(),
    requirements: pd.DataFrame | None = None,
) -> list[dict[str, Any]]:
    """Return ranked eligible resources; preferences are optional and deterministic."""
    profile_values = validate_skill_profile(profile)
    if analysis.target_career == "":
        raise ValueError("Phase 5 analysis must contain a target career")
    prefs = preferences or ResourcePreferences()
    catalog = load_resources() if resources is None else load_resources(resources)
    gaps = _gap_weights(analysis)
    career_requirements_by_skill = {item.skill: item.importance_weight for item in analysis.skill_analysis
                                    if item.importance_weight is not None}
    interests = set(prefs.preferred_skills)
    if not gaps and not interests:
        return []
    candidates = []
    for row in catalog.itertuples(index=False):
        if prefs.resource_type and row.resource_type.casefold() != prefs.resource_type.casefold():
            continue
        if prefs.difficulty and row.difficulty != prefs.difficulty:
            continue
        if prefs.available_hours is not None and float(row.estimated_hours) > prefs.available_hours:
            continue
        if row.skill not in gaps and row.skill not in interests:
            continue
        candidates.append(row)
    if not candidates or prefs.max_recommendations == 0:
        return []
    query = student_gap_vector(analysis, requirements=requirements)
    matrix = np.vstack([resource_skill_vector(row.skill, career=analysis.target_career,
                                              requirements=requirements) for row in candidates])
    similarities = batch_cosine_similarity(query, matrix)
    gap_total = sum(gaps.values())
    output = []
    for row, similarity in zip(candidates, similarities, strict=True):
        prerequisite_names = [item.strip() for item in row.prerequisites.split(";") if item.strip().casefold() not in {"none", "no prerequisites", ""}]
        unmet, unassessed = [], []
        for skill in prerequisite_names:
            score = profile_values[skill]
            if score is None:
                unassessed.append(skill)
            elif score < readiness_policy.prerequisite_min_proficiency:
                unmet.append(skill)
        target_score = profile_values[row.skill]
        if target_score is None:
            unassessed.append(row.skill)
        difficulty_floor = readiness_policy.difficulty_minimums[row.difficulty]
        difficulty_gap = [row.skill] if target_score is not None and target_score < difficulty_floor else []
        readiness = "assessment_required" if unassessed else "prerequisites_required" if unmet or difficulty_gap else "ready_to_learn"
        covered_gap = gaps.get(row.skill, 0.0)
        largest_gap = max(gaps.values(), default=0.0)
        relevance = covered_gap / largest_gap if largest_gap > 0 else (1.0 if row.skill in interests else 0.0)
        difficulty_score = 1.0 if target_score is not None and target_score >= difficulty_floor else (
            0.0 if target_score is None or difficulty_floor == 0 else target_score / difficulty_floor
        )
        has_preferences = bool(prefs.resource_type or prefs.difficulty or prefs.available_hours is not None or interests)
        preference_score = (1.0 if row.skill in interests else 0.0) if interests else None
        components = {
            "content_similarity": float(similarity),
            "skill_gap_relevance": min(1.0, max(0.0, relevance)),
            "difficulty_compatibility": min(1.0, max(0.0, difficulty_score)),
            "preference_compatibility": preference_score if has_preferences else None,
        }
        score, components = combine_scores(components, ranking_weights)
        gap_reasons = [skill for skill in gaps if skill == row.skill]
        explanation = explain_recommendation(
            recommendation_type="resource", relevant_skills=gap_reasons or [row.skill],
            target_career=analysis.target_career, difficulty=row.difficulty,
            estimated_hours=float(row.estimated_hours), readiness=readiness,
            score_components=components, verification_status=row.verification_status,
            prerequisite_skills=sorted(set(unmet)), unassessed_prerequisites=sorted(set(unassessed)),
            career_relevance=row.skill in career_requirements_by_skill,
            difficulty_skills_to_strengthen=difficulty_gap,
        )
        candidates_skills = [row.skill]
        output.append({
            "recommendation_id": str(row.resource_id), "title": str(row.title), "recommendation_type": "resource",
            "target_career": analysis.target_career, "relevant_skills": candidates_skills,
            "career_relevance": row.skill in career_requirements_by_skill,
            "career_importance_weight": career_requirements_by_skill.get(row.skill),
            "ranking_score": score, "score_components": components,
            "difficulty": str(row.difficulty), "estimated_hours": float(row.estimated_hours),
            "resource_type": str(row.resource_type), "source": str(row.source),
            "prerequisite_readiness": readiness, "prerequisite_skills": prerequisite_names,
            "unmet_prerequisite_skills": sorted(set(unmet)), "unassessed_prerequisite_skills": sorted(set(unassessed)),
            "difficulty_skills_to_strengthen": difficulty_gap,
            "verification_status": str(row.verification_status), "url": str(row.url),
            "explanation": explanation, "limitations": list(analysis.limitations),
        })
    ranked = deterministic_order(output)
    seen, unique = set(), []
    for item in ranked:
        if item["recommendation_id"] not in seen:
            seen.add(item["recommendation_id"]); unique.append(item)
    return unique[:prefs.max_recommendations]
