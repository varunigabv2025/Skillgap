"""Deterministic roadmap explanation helpers."""
from __future__ import annotations


def explain_skill_inclusion(skill: str, reason: str) -> str:
    return f"{skill} is included because {reason}."


def explain_prerequisite(prerequisite: str, dependent: str, threshold: float) -> str:
    return f"{prerequisite} is planned before {dependent}; the configured mandatory proficiency threshold is {threshold:g}."


def explain_blocked(task_title: str, prerequisites: list[str]) -> str:
    return f"{task_title} is blocked until prerequisite task(s) are completed and any required proficiency is verified: {', '.join(prerequisites)}."


def explain_assessment(skill: str) -> str:
    return f"{skill} has no current assessment, so proficiency is unknown and must be assessed before readiness is determined."


def explain_activity(activity: dict, skill: str) -> str:
    score = activity.get("ranking_score")
    component = "; ".join(f"{key}={value:.3f}" for key, value in sorted(activity.get("score_components", {}).items()) if isinstance(value, (int, float)))
    return f"Selected {activity.get('title', 'activity')} for {skill}; recommendation score={score if score is not None else 'unavailable'}; {component or 'no ranking components supplied'}."


def explain_revision(reason: str, added: list[str], removed: list[str], reordered: list[str]) -> str:
    return f"Roadmap revised because {reason}; added={len(added)}, removed={len(removed)}, reordered={len(reordered)} task(s)."
