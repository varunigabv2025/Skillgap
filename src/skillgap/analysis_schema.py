"""Lightweight JSON-compatible schemas and independent skill-input validation."""

from __future__ import annotations

import math
from dataclasses import asdict, dataclass
from numbers import Real
from typing import Any

from .data_validation import SKILLS


@dataclass(frozen=True)
class ValidationIssue:
    code: str
    message: str
    field: str | None = None

    def to_dict(self) -> dict[str, str | None]:
        return asdict(self)


class SkillGapValidationError(ValueError):
    def __init__(self, message: str, *, code: str = "invalid_input", field: str | None = None) -> None:
        super().__init__(message)
        self.issue = ValidationIssue(code=code, message=message, field=field)

    def to_dict(self) -> dict[str, str | None]:
        return self.issue.to_dict()


def validate_skill_profile(profile: Any) -> dict[str, float | None]:
    """Normalize a skills-only mapping; zero is assessed while None/absence is not."""
    if not isinstance(profile, dict):
        raise SkillGapValidationError("student profile must be a dictionary", code="invalid_profile_type")
    unknown = sorted(set(profile) - set(SKILLS))
    if unknown:
        raise SkillGapValidationError(f"unsupported skill name(s): {', '.join(unknown)}", code="unsupported_skill")
    result: dict[str, float | None] = {}
    for skill in SKILLS:
        value = profile.get(skill)
        if value is None:
            result[skill] = None
            continue
        if isinstance(value, bool) or not isinstance(value, Real):
            raise SkillGapValidationError(f"'{skill}' must be a numeric score from 0 to 100 or null", code="invalid_score_type", field=skill)
        score = float(value)
        if not math.isfinite(score):
            raise SkillGapValidationError(f"'{skill}' must be finite; use null for an unassessed skill", code="non_finite_score", field=skill)
        if not 0 <= score <= 100:
            raise SkillGapValidationError(f"'{skill}' must be between 0 and 100 inclusive", code="score_out_of_range", field=skill)
        result[skill] = score
    return result


@dataclass(frozen=True)
class SkillAnalysis:
    skill: str
    current_proficiency: float | None
    required_proficiency: float | None
    importance_weight: float | None
    absolute_gap: float | None
    relative_gap: float | None
    weighted_gap: float | None
    skill_coverage: float | None
    assessment_status: str
    priority_score: float | None
    priority_tier: str

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass(frozen=True)
class AssessmentCompleteness:
    assessed_weight: float
    total_applicable_weight: float
    completeness_pct: float
    assessed_skill_count: int
    unassessed_skill_count: int
    applicable_skill_count: int
    is_complete: bool

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass(frozen=True)
class CoverageResult:
    value_pct: float | None
    status: str
    assessed_weight: float
    applicable_weight: float
    interpretation: str

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass(frozen=True)
class CareerSkillGapAnalysis:
    target_career: str
    overall_skill_coverage: CoverageResult
    assessment_completeness: AssessmentCompleteness
    skill_analysis: tuple[SkillAnalysis, ...]
    identified_skill_gaps: tuple[str, ...]
    requirements_met: tuple[str, ...]
    requirements_exceeded: tuple[str, ...]
    unassessed_skills: tuple[str, ...]
    priority_ranked_gaps: tuple[SkillAnalysis, ...]
    priority_categories: dict[str, tuple[str, ...]]
    total_applicable_skill_count: int
    requirement_source: tuple[str, ...]
    limitations: tuple[str, ...]

    def to_dict(self) -> dict[str, Any]:
        return {
            "target_career": self.target_career,
            "overall_skill_coverage": self.overall_skill_coverage.to_dict(),
            "assessment_completeness": self.assessment_completeness.to_dict(),
            "skill_analysis": [item.to_dict() for item in self.skill_analysis],
            "identified_skill_gaps": list(self.identified_skill_gaps),
            "requirements_met": list(self.requirements_met),
            "requirements_exceeded": list(self.requirements_exceeded),
            "unassessed_skills": list(self.unassessed_skills),
            "priority_ranked_gaps": [item.to_dict() for item in self.priority_ranked_gaps],
            "priority_categories": {key: list(values) for key, values in self.priority_categories.items()},
            "total_applicable_skill_count": self.total_applicable_skill_count,
            "requirement_source": list(self.requirement_source),
            "limitations": list(self.limitations),
        }


@dataclass(frozen=True)
class CareerComparisonEntry:
    career: str
    skill_coverage_pct: float | None
    coverage_status: str
    assessment_completeness_pct: float
    assessed_skill_count: int
    applicable_skill_count: int
    skill_gaps: tuple[str, ...]
    top_assessed_gaps: tuple[str, ...]
    skill_analysis: tuple[SkillAnalysis, ...]

    def to_dict(self) -> dict[str, Any]:
        return {
            "career": self.career,
            "skill_coverage_pct": self.skill_coverage_pct,
            "coverage_status": self.coverage_status,
            "assessment_completeness_pct": self.assessment_completeness_pct,
            "assessed_skill_count": self.assessed_skill_count,
            "applicable_skill_count": self.applicable_skill_count,
            "skill_gaps": list(self.skill_gaps),
            "top_assessed_gaps": list(self.top_assessed_gaps),
            "skill_analysis": [skill.to_dict() for skill in self.skill_analysis],
        }


@dataclass(frozen=True)
class CareerComparison:
    comparison_status: str
    completeness_varies_across_careers: bool
    incomplete_assessments_present: bool
    definitive_order_available: bool
    comparison_order: tuple[str, ...] | None
    exploratory_coverage_order: tuple[str, ...] | None
    order_interpretation: str
    careers: tuple[CareerComparisonEntry, ...]
    selected_career_analysis: CareerSkillGapAnalysis | None
    limitations: tuple[str, ...]

    def to_dict(self) -> dict[str, Any]:
        return {
            "comparison_status": self.comparison_status,
            "completeness_varies_across_careers": self.completeness_varies_across_careers,
            "incomplete_assessments_present": self.incomplete_assessments_present,
            "definitive_order_available": self.definitive_order_available,
            "comparison_order": list(self.comparison_order) if self.comparison_order is not None else None,
            "exploratory_coverage_order": list(self.exploratory_coverage_order) if self.exploratory_coverage_order is not None else None,
            "order_interpretation": self.order_interpretation,
            "careers": [item.to_dict() for item in self.careers],
            "selected_career_analysis": self.selected_career_analysis.to_dict() if self.selected_career_analysis else None,
            "limitations": list(self.limitations),
        }
