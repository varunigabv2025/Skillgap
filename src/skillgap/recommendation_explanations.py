"""Deterministic evidence-based explanations for recommendation records."""

from __future__ import annotations

from typing import Any


def explain_recommendation(
    *, recommendation_type: str,
    relevant_skills: list[str],
    target_career: str,
    difficulty: str,
    estimated_hours: float,
    readiness: str,
    score_components: dict[str, float | None],
    verification_status: str | None = None,
    prerequisite_skills: list[str] | None = None,
    unassessed_prerequisites: list[str] | None = None,
    career_relevance: bool = True,
    difficulty_skills_to_strengthen: list[str] | None = None,
) -> str:
    covered = ", ".join(relevant_skills) if relevant_skills else "no assessed gap skills directly"
    if career_relevance:
        parts = [f"Relevant to {target_career} through {covered}."]
    else:
        parts = [f"Matches a stated interest in {covered}; it is not listed as an applicable illustrative requirement for {target_career}."]
    parts.append(f"Difficulty compatibility is {score_components.get('difficulty_compatibility')!s}; prerequisite status is {readiness}.")
    if prerequisite_skills:
        parts.append("Prerequisite skills to strengthen: " + ", ".join(prerequisite_skills) + ".")
    if unassessed_prerequisites:
        parts.append("Assess before proceeding: " + ", ".join(unassessed_prerequisites) + ".")
    if difficulty_skills_to_strengthen:
        parts.append("Current scores below the configured illustrative difficulty level: " + ", ".join(difficulty_skills_to_strengthen) + ".")
    parts.append(f"Estimated effort: {estimated_hours:g} hours.")
    if verification_status is not None:
        parts.append(f"Catalog verification status: {verification_status}.")
    parts.append(f"Ranking components: {score_components}.")
    parts.append("Completion is practice, not proof of skill mastery.")
    return " ".join(parts)
