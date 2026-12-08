"""Unified JSON-friendly interface for Phase 6 content-based recommendations."""

from __future__ import annotations

import argparse
import json
import sys
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any

import pandas as pd

from .career_requirements import DEFAULT_REQUIREMENTS_PATH, load_career_requirements
from .data_validation import CAREERS, SKILLS
from .project_loader import load_projects
from .project_recommender import recommend_projects
from .resource_loader import load_resources
from .resource_recommender import ReadinessPolicy, ResourcePreferences, recommend_resources
from .recommendation_ranking import RankingWeights
from .skill_gap import analyze_skill_gaps

ROOT = Path(__file__).resolve().parents[2]


@dataclass(frozen=True)
class RecommendationResponse:
    target_career: str
    assessment_completeness_pct: float
    resources: tuple[dict[str, Any], ...]
    projects: tuple[dict[str, Any], ...]
    resource_groups: dict[str, tuple[dict[str, Any], ...]]
    project_groups: dict[str, tuple[dict[str, Any], ...]]
    limitations: tuple[str, ...]

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def recommend_for_career(
    profile: dict[str, Any], career: str, *, requirements: pd.DataFrame | str | Path | None = None,
    resources: pd.DataFrame | str | Path | None = None, projects: pd.DataFrame | str | Path | None = None,
    top_k: int = 5, preferences: ResourcePreferences | None = None,
    project_difficulty: str | None = None, available_project_hours: float | None = None,
    preferred_skills: tuple[str, ...] = (), ranking_weights: RankingWeights = RankingWeights(),
    readiness_policy: ReadinessPolicy = ReadinessPolicy(),
) -> RecommendationResponse:
    requirement_frame = load_career_requirements(DEFAULT_REQUIREMENTS_PATH if requirements is None else requirements)
    resource_frame = load_resources() if resources is None else load_resources(resources)
    project_frame = load_projects() if projects is None else load_projects(projects)
    analysis = analyze_skill_gaps(profile, career, requirement_frame)
    resource_preferences = preferences or ResourcePreferences(max_recommendations=top_k)
    resource_preferences = ResourcePreferences(
        resource_type=resource_preferences.resource_type, difficulty=resource_preferences.difficulty,
        available_hours=resource_preferences.available_hours, preferred_skills=resource_preferences.preferred_skills,
        max_recommendations=min(resource_preferences.max_recommendations, top_k),
    )
    resource_results = recommend_resources(
        profile, analysis, resource_frame, preferences=resource_preferences, ranking_weights=ranking_weights,
        readiness_policy=readiness_policy, requirements=requirement_frame,
    )
    project_results = recommend_projects(
        profile, analysis, project_frame, top_k=top_k, max_hours=available_project_hours,
        difficulty=project_difficulty, preferred_skills=preferred_skills,
        ranking_weights=ranking_weights, readiness_policy=readiness_policy, requirements=requirement_frame,
    )
    resource_results = resource_results[:resource_preferences.max_recommendations]
    resource_groups = {key: tuple(item for item in resource_results if item["prerequisite_readiness"] == key)
                       for key in ("ready_to_learn", "prerequisites_required", "assessment_required")}
    project_groups = {key: tuple(item for item in project_results if item["prerequisite_readiness"] == key)
                      for key in ("ready_to_attempt", "stretch_project", "assessment_required")}
    return RecommendationResponse(
        target_career=career,
        assessment_completeness_pct=analysis.assessment_completeness.completeness_pct,
        resources=tuple(resource_results), projects=tuple(project_results),
        resource_groups=resource_groups, project_groups=project_groups, limitations=analysis.limitations,
    )


def recommend_learning_resources(profile: dict[str, Any], career: str, **kwargs: Any) -> list[dict[str, Any]]:
    return list(recommend_for_career(profile, career, **kwargs).resources)


def recommend_practical_projects(profile: dict[str, Any], career: str, **kwargs: Any) -> list[dict[str, Any]]:
    return list(recommend_for_career(profile, career, **kwargs).projects)


def recommend_combined(profile: dict[str, Any], career: str, **kwargs: Any) -> dict[str, Any]:
    return recommend_for_career(profile, career, **kwargs).to_dict()


def recommend_for_skill(profile: dict[str, Any], career: str, skill: str, **kwargs: Any) -> dict[str, list[dict[str, Any]]]:
    if skill not in SKILLS:
        raise ValueError(f"unsupported skill: {skill}")
    original_preferences = kwargs.pop("preferences", None) or ResourcePreferences()
    kwargs["preferences"] = ResourcePreferences(
        resource_type=original_preferences.resource_type,
        difficulty=original_preferences.difficulty,
        available_hours=original_preferences.available_hours,
        preferred_skills=tuple(sorted(set(original_preferences.preferred_skills) | {skill})),
        max_recommendations=max(original_preferences.max_recommendations, 100),
    )
    kwargs["preferred_skills"] = tuple(sorted(set(kwargs.get("preferred_skills", ())) | {skill}))
    kwargs["top_k"] = max(kwargs.get("top_k", 5), 100)
    result = recommend_for_career(profile, career, **kwargs)
    return {
        "resources": [item for item in result.resources if skill in item["relevant_skills"]],
        "projects": [item for item in result.projects if skill in item["practice_skills"]],
    }


def batch_recommendations(profiles: list[dict[str, Any]], careers: tuple[str, ...] = CAREERS, **kwargs: Any) -> list[dict[str, Any]]:
    results = []
    for profile in profiles:
        profile_id = str(profile.get("profile_id", f"profile_{len(results) + 1}"))
        values = {key: value for key, value in profile.items() if key != "profile_id"}
        for career in careers:
            results.append({"profile_id": profile_id, **recommend_for_career(values, career, **kwargs).to_dict()})
    return results


def _load_profile(path: Path) -> list[dict[str, Any]]:
    payload = json.loads(path.read_text(encoding="utf-8"))
    profiles = payload.get("profiles") if isinstance(payload, dict) and "profiles" in payload else [payload] if isinstance(payload, dict) else payload
    if not isinstance(profiles, list) or any(not isinstance(item, dict) for item in profiles):
        raise ValueError("profile JSON must be an object, list, or object containing a profiles list")
    return profiles


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument("--profile-json", type=Path)
    source.add_argument("--examples", type=Path)
    parser.add_argument("--career", choices=CAREERS)
    parser.add_argument("--kind", choices=("resources", "projects", "combined"), default="combined")
    parser.add_argument("--top-k", type=int, default=5)
    parser.add_argument("--difficulty", choices=("beginner", "intermediate", "advanced"))
    parser.add_argument("--resource-type")
    parser.add_argument("--available-hours", type=float)
    parser.add_argument("--preferred-skills", nargs="*", choices=SKILLS, default=[])
    parser.add_argument("--for-skill", choices=SKILLS, help="return only recommendations that practise this skill")
    parser.add_argument("--requirements", type=Path, default=DEFAULT_REQUIREMENTS_PATH)
    parser.add_argument("--resources", type=Path, default=ROOT / "data/raw/resources.csv")
    parser.add_argument("--projects", type=Path, default=ROOT / "data/raw/projects.csv")
    parser.add_argument("--output", type=Path)
    args = parser.parse_args(argv)
    try:
        profiles = _load_profile(args.profile_json or args.examples)
        if args.examples and args.career is None:
            batch_interests = tuple(sorted(set(args.preferred_skills) | ({args.for_skill} if args.for_skill else set())))
            results = batch_recommendations(profiles, requirements=args.requirements, resources=args.resources,
                projects=args.projects, top_k=args.top_k,
                preferences=ResourcePreferences(resource_type=args.resource_type, difficulty=args.difficulty,
                    available_hours=args.available_hours, preferred_skills=batch_interests, max_recommendations=args.top_k),
                project_difficulty=args.difficulty, available_project_hours=args.available_hours,
                preferred_skills=batch_interests)
            if args.for_skill:
                for row in results:
                    row["resources"] = [item for item in row["resources"] if args.for_skill in item["relevant_skills"]]
                    row["projects"] = [item for item in row["projects"] if args.for_skill in item["practice_skills"]]
            if args.kind != "combined":
                key = "resources" if args.kind == "resources" else "projects"
                results = [{**{k: v for k, v in row.items() if k != "resources" and k != "projects"}, key: row[key]} for row in results]
        else:
            if args.career is None:
                parser.error("--career is required with --profile-json")
            results = []
            for item in profiles:
                profile_id = item.get("profile_id")
                values = {key: value for key, value in item.items() if key != "profile_id"}
                preferences = ResourcePreferences(resource_type=args.resource_type, difficulty=args.difficulty,
                    available_hours=args.available_hours, preferred_skills=tuple(args.preferred_skills), max_recommendations=args.top_k)
                if args.for_skill:
                    specific = recommend_for_skill(values, args.career, args.for_skill, requirements=args.requirements,
                        resources=args.resources, projects=args.projects, top_k=args.top_k, preferences=preferences,
                        project_difficulty=args.difficulty, available_project_hours=args.available_hours,
                        preferred_skills=tuple(args.preferred_skills))
                    payload = {"resources": specific["resources"], "projects": specific["projects"]}
                else:
                    response = recommend_for_career(values, args.career, requirements=args.requirements,
                        resources=args.resources, projects=args.projects, top_k=args.top_k, preferences=preferences,
                        project_difficulty=args.difficulty, available_project_hours=args.available_hours,
                        preferred_skills=tuple(args.preferred_skills))
                    payload = response.to_dict()
                payload = payload if args.kind == "combined" else {args.kind: payload[args.kind]}
                results.append(({"profile_id": profile_id} if profile_id is not None else {}) | payload)
            if len(results) == 1:
                results = results[0]
        output = json.dumps(results, indent=2, allow_nan=False)
        if args.output:
            args.output.parent.mkdir(parents=True, exist_ok=True)
            args.output.write_text(output + "\n", encoding="utf-8")
        print(output)
        return 0
    except (OSError, json.JSONDecodeError, ValueError) as exc:
        print(f"Recommendation error: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
