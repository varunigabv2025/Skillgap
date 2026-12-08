"""Stable ten-skill feature vectors shared by Phase 6 candidates and profiles."""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

import numpy as np
import pandas as pd

from .analysis_schema import CareerSkillGapAnalysis
from .career_requirements import get_career_requirements
from .data_validation import SKILLS

SKILL_TO_INDEX = {skill: index for index, skill in enumerate(SKILLS)}


def normalize_vector(vector: Any) -> np.ndarray:
    values = np.asarray(vector, dtype=float)
    if values.ndim != 1 or values.size != len(SKILLS):
        raise ValueError(f"feature vector must be one-dimensional with {len(SKILLS)} values")
    if not np.isfinite(values).all() or (values < 0).any():
        raise ValueError("feature vector values must be finite and non-negative")
    norm = float(np.linalg.norm(values))
    return values / norm if norm > 0 else np.zeros_like(values)


def _career_weights(career: str, requirements: pd.DataFrame | None) -> np.ndarray:
    result = np.ones(len(SKILLS), dtype=float)
    if requirements is None:
        return result
    rows = get_career_requirements(requirements, career)
    result.fill(0.0)
    for row in rows.itertuples(index=False):
        result[SKILL_TO_INDEX[row.skill]] = float(row.importance_weight)
    return result


def student_gap_vector(
    analysis: CareerSkillGapAnalysis | Mapping[str, Any],
    *, career: str | None = None,
    requirements: pd.DataFrame | None = None,
    normalize: bool = True,
) -> np.ndarray:
    """Use Phase 5 weighted relative gaps; unassessed and N/A dimensions stay zero."""
    payload = analysis.to_dict() if isinstance(analysis, CareerSkillGapAnalysis) else analysis
    if not isinstance(payload, Mapping):
        raise TypeError("analysis must be a Phase 5 analysis or its mapping")
    career_name = career or payload.get("target_career")
    if not isinstance(career_name, str):
        raise ValueError("a target career is required to build a gap vector")
    values = np.zeros(len(SKILLS), dtype=float)
    entries = payload.get("skill_analysis", ())
    for item in entries:
        skill = item.get("skill")
        gap = item.get("weighted_gap")
        status = item.get("assessment_status")
        if skill in SKILL_TO_INDEX and gap is not None and status != "unassessed":
            values[SKILL_TO_INDEX[skill]] = float(gap)
    # Phase 5's weighted_gap already includes the target career's importance
    # weight, so applying it again here would double-count career weighting.
    del requirements
    return normalize_vector(values) if normalize else values


def resource_skill_vector(
    skill: str,
    *, career: str | None = None,
    requirements: pd.DataFrame | None = None,
    normalize: bool = True,
) -> np.ndarray:
    if skill not in SKILL_TO_INDEX:
        raise ValueError(f"unsupported skill: {skill}")
    values = np.zeros(len(SKILLS), dtype=float)
    values[SKILL_TO_INDEX[skill]] = 1.0
    if career is not None and requirements is not None:
        values *= _career_weights(career, requirements)
    return normalize_vector(values) if normalize else values


def project_skill_vector(
    skills: tuple[str, ...] | list[str] | set[str],
    *, career: str | None = None,
    requirements: pd.DataFrame | None = None,
    normalize: bool = True,
) -> np.ndarray:
    values = np.zeros(len(SKILLS), dtype=float)
    for skill in skills:
        if skill not in SKILL_TO_INDEX:
            raise ValueError(f"unsupported skill: {skill}")
        values[SKILL_TO_INDEX[skill]] = 1.0
    if career is not None and requirements is not None:
        values *= _career_weights(career, requirements)
    return normalize_vector(values) if normalize else values
