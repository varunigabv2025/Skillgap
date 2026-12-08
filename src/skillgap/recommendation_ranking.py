"""Configurable deterministic weighted ranking for Phase 6 recommendations."""

from __future__ import annotations

from dataclasses import dataclass
from math import isfinite
from numbers import Real
from typing import Mapping


@dataclass(frozen=True)
class RankingWeights:
    content_similarity: float = 0.45
    skill_gap_relevance: float = 0.30
    difficulty_compatibility: float = 0.15
    preference_compatibility: float = 0.10

    def __post_init__(self) -> None:
        values = self.as_dict()
        if any(isinstance(value, bool) or not isinstance(value, Real) or not isfinite(float(value)) or value < 0 for value in values.values()):
            raise ValueError("ranking weights must be finite and non-negative")
        if sum(values.values()) <= 0:
            raise ValueError("at least one ranking weight must be positive")

    def as_dict(self) -> dict[str, float]:
        return {
            "content_similarity": self.content_similarity,
            "skill_gap_relevance": self.skill_gap_relevance,
            "difficulty_compatibility": self.difficulty_compatibility,
            "preference_compatibility": self.preference_compatibility,
        }

    def normalized(self) -> dict[str, float]:
        values = self.as_dict()
        total = sum(float(value) for value in values.values())
        return {name: float(value) / total for name, value in values.items()}


def combine_scores(
    components: Mapping[str, float | None], weights: RankingWeights = RankingWeights(),
) -> tuple[float, dict[str, float | None]]:
    configured = weights.normalized()
    available: dict[str, float] = {}
    normalized_components: dict[str, float | None] = {}
    for name, weight in configured.items():
        value = components.get(name)
        if value is None:
            normalized_components[name] = None
            continue
        score = float(value)
        if not isfinite(score) or not 0 <= score <= 1:
            raise ValueError(f"component '{name}' must be within [0, 1]")
        normalized_components[name] = score
        if weight > 0:
            available[name] = score
    total_weight = sum(configured[name] for name in available)
    if not available or total_weight <= 0:
        raise ValueError("no positively weighted ranking components are available")
    combined = sum(configured[name] * value for name, value in available.items()) / total_weight
    return float(combined), normalized_components


def deterministic_order(records: list[dict]) -> list[dict]:
    return sorted(records, key=lambda item: (-item["ranking_score"], item.get("title", "").casefold(), item.get("recommendation_id", "")))
