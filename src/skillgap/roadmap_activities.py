"""Adapt Phase 6 resources and projects into per-skill roadmap activities."""
from __future__ import annotations

from typing import Any


def activities_for_skill(recommendation: dict[str, Any], skill: str, *, excluded_ids: set[str] | None = None) -> dict[str, list[dict[str, Any]]]:
    excluded_ids = excluded_ids or set()
    resources, projects = [], []
    for source, target, key in ((recommendation.get("resources", []), resources, "relevant_skills"),
                                (recommendation.get("projects", []), projects, "practice_skills")):
        for item in source:
            identifier = item.get("recommendation_id")
            if skill not in item.get(key, []) or identifier in excluded_ids:
                continue
            target.append({**item, "estimated_duration_hours": item.get("estimated_hours"),
                           "immediately_available": item.get("prerequisite_readiness") in {"ready_to_learn", "ready_to_attempt"},
                           "resource_verification_status": item.get("verification_status", "not_applicable"),
                           "recommendation_explanation": item.get("explanation", "")})
    return {"resources": resources, "projects": projects,
            "coverage_limitation": None if resources or projects else f"No matching catalog activity was found for {skill}; no content was fabricated."}
