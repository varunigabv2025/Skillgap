"""Run a small end-to-end demonstration against the configured PostgreSQL database."""

import argparse
import json
from datetime import datetime, timezone
from pathlib import Path

from sqlalchemy import func, select, text
from fastapi.testclient import TestClient

from backend.app.database import Base, SessionLocal
from backend.app.main import app
from backend.app.models import (CareerPrediction, LearningRoadmap, ProgressEvent,
                                SkillAssessment, SkillGapAnalysis, StudentProfile)


def run_demo(output_dir: Path) -> dict:
    output_dir.mkdir(parents=True, exist_ok=True)
    results = {}

    def expect(name: str, response, expected: int):
        results[name] = {"status_code": response.status_code, "expected_status": expected,
                         "passed": response.status_code == expected}
        if response.status_code != expected:
            raise RuntimeError(f"{name} returned {response.status_code}; expected {expected}")
        return response

    with SessionLocal() as session:
        database_version = session.execute(text("SELECT version()")).scalar_one()
        migrated = session.execute(text("SELECT to_regclass('public.alembic_version')")).scalar_one()
        if migrated is None:
            raise RuntimeError("Alembic migration table is missing; run migrations before the demonstration")
        public_tables = sorted(session.execute(text(
            "SELECT table_name FROM information_schema.tables WHERE table_schema='public'"
        )).scalars())
        migration_revision = session.execute(text("SELECT version_num FROM alembic_version")).scalar_one()
        application_tables = sorted(set(Base.metadata.tables) & set(public_tables))
        if len(application_tables) != 10:
            raise RuntimeError(f"Expected 10 migrated application tables, found {len(application_tables)}")

    profile_id = other_id = None
    cleanup_profiles = []
    deleted_profile_counts = {}
    try:
        with TestClient(app) as client:
            expect("health", client.get("/health"), 200)
            expect("readiness", client.get("/ready"), 200)
            expect("openapi", client.get("/openapi.json"), 200)
            expect("career_catalog", client.get("/api/v1/careers"), 200)
            expect("skill_catalog", client.get("/api/v1/skills"), 200)

            profile_response = expect("profile_create", client.post("/api/v1/profiles", json={"display_name": "CI demonstration"}), 201)
            profile = profile_response.json()
            profile_id, token = profile["profile_id"], profile["access_token"]
            cleanup_profiles.append((profile_id, token))
            headers = {"X-Profile-Token": token}
            with SessionLocal() as session:
                persisted_hash = session.get(StudentProfile, profile_id).token_hash
                if persisted_hash == token:
                    raise RuntimeError("A plaintext profile token was persisted")

            expect("profile_read", client.get(f"/api/v1/profiles/{profile_id}", headers=headers), 200)
            expect("assessment_write", client.put(f"/api/v1/profiles/{profile_id}/assessments", headers=headers,
                json={"skills": {"python": 75, "sql": 50, "statistics": 45}}), 200)
            expect("assessment_read", client.get(f"/api/v1/profiles/{profile_id}/assessments", headers=headers), 200)
            expect("assessment_history", client.get(f"/api/v1/profiles/{profile_id}/assessment-history", headers=headers), 200)
            expect("career_prediction", client.post("/api/v1/predictions", headers=headers,
                json={"profile_id": profile_id}), 200)
            expect("prediction_history", client.get(f"/api/v1/profiles/{profile_id}/predictions", headers=headers), 200)

            other = expect("second_profile_create", client.post("/api/v1/profiles", json={}), 201).json()
            other_id = other["profile_id"]
            cleanup_profiles.append((other_id, other["access_token"]))
            expect("cross_profile_denied", client.get(f"/api/v1/profiles/{profile_id}",
                headers={"X-Profile-Token": other["access_token"]}), 404)

            payload = {"profile_id": profile_id, "career": "Machine Learning Engineer"}
            expect("skill_gap", client.post("/api/v1/skill-gap/analyze", headers=headers, json=payload), 200)
            expect("career_comparison", client.post("/api/v1/skill-gap/compare", headers=headers,
                json={"profile_id": profile_id}), 200)
            expect("resource_recommendations", client.post("/api/v1/recommendations/resources", headers=headers, json=payload), 200)
            expect("project_recommendations", client.post("/api/v1/recommendations/projects", headers=headers, json=payload), 200)
            expect("combined_recommendations", client.post("/api/v1/recommendations/combined", headers=headers, json=payload), 200)

            roadmap = expect("roadmap_create", client.post("/api/v1/roadmaps", headers=headers,
                json={**payload, "weekly_hours": 6}), 201).json()
            roadmap_id = roadmap["roadmap_id"]
            expect("roadmap_read", client.get(f"/api/v1/roadmaps/{roadmap_id}", headers=headers), 200)
            expect("roadmap_tasks", client.get(f"/api/v1/roadmaps/{roadmap_id}/tasks", headers=headers), 200)
            expect("roadmap_schedule", client.get(f"/api/v1/roadmaps/{roadmap_id}/schedule", headers=headers), 200)
            expect("roadmap_milestones", client.get(f"/api/v1/roadmaps/{roadmap_id}/milestones", headers=headers), 200)
            expect("roadmap_next_tasks", client.get(f"/api/v1/roadmaps/{roadmap_id}/next-tasks", headers=headers), 200)
            expect("roadmap_progress", client.get(f"/api/v1/roadmaps/{roadmap_id}/progress", headers=headers), 200)
            expect("roadmap_progress_history", client.get(f"/api/v1/roadmaps/{roadmap_id}/progress-history", headers=headers), 200)
            expect("roadmap_reassessment", client.post(f"/api/v1/roadmaps/{roadmap_id}/reassessments", headers=headers,
                json={"skill_id": "python", "proficiency": 80}), 200)
            expect("roadmap_revision", client.post(f"/api/v1/roadmaps/{roadmap_id}/revise", headers=headers,
                json={"skill_id": "python", "proficiency": 80}), 200)
            expect("roadmap_revision_history", client.get(f"/api/v1/roadmaps/{roadmap_id}/revisions", headers=headers), 200)
            expect("profile_roadmaps", client.get(f"/api/v1/profiles/{profile_id}/roadmaps", headers=headers), 200)
            expect("profile_skill_gap_history", client.get(f"/api/v1/profiles/{profile_id}/skill-gap-history", headers=headers), 200)

            expect("model_explainability_metadata", client.get("/api/v1/explainability/model"), 200)
            expect("global_explainability", client.get("/api/v1/explainability/global"), 200)
            expect("model_reliability", client.get("/api/v1/explainability/reliability"), 200)
            expect("career_detail", client.get("/api/v1/careers/Machine%20Learning%20Engineer"), 200)
            expect("career_requirements", client.get("/api/v1/careers/Machine%20Learning%20Engineer/requirements"), 200)
            expect("skill_detail", client.get("/api/v1/skills/python"), 200)
            expect("skill_prerequisites", client.get("/api/v1/skills/python/prerequisites"), 200)

            with SessionLocal() as session:
                deleted_profile_counts = {
                    "skill_assessments": session.scalar(select(func.count()).select_from(SkillAssessment).where(SkillAssessment.profile_id == profile_id)),
                    "predictions": session.scalar(select(func.count()).select_from(CareerPrediction).where(CareerPrediction.profile_id == profile_id)),
                    "skill_gap_analyses": session.scalar(select(func.count()).select_from(SkillGapAnalysis).where(SkillGapAnalysis.profile_id == profile_id)),
                    "roadmaps": session.scalar(select(func.count()).select_from(LearningRoadmap).where(LearningRoadmap.profile_id == profile_id)),
                    "progress_events": session.scalar(select(func.count()).select_from(ProgressEvent).where(ProgressEvent.profile_id == profile_id)),
                }
            expect("profile_delete", client.delete(f"/api/v1/profiles/{profile_id}", headers=headers), 204)
            cleanup_profiles = [(item_id, item_token) for item_id, item_token in cleanup_profiles if item_id != profile_id]
            profile_id = None
            with SessionLocal() as session:
                remaining = session.scalar(select(func.count()).select_from(StudentProfile).where(StudentProfile.profile_id == profile["profile_id"]))
                child_counts = {
                    "skill_assessments": session.scalar(select(func.count()).select_from(SkillAssessment).where(SkillAssessment.profile_id == profile["profile_id"])),
                    "predictions": session.scalar(select(func.count()).select_from(CareerPrediction).where(CareerPrediction.profile_id == profile["profile_id"])),
                    "skill_gap_analyses": session.scalar(select(func.count()).select_from(SkillGapAnalysis).where(SkillGapAnalysis.profile_id == profile["profile_id"])),
                    "roadmaps": session.scalar(select(func.count()).select_from(LearningRoadmap).where(LearningRoadmap.profile_id == profile["profile_id"])),
                    "progress_events": session.scalar(select(func.count()).select_from(ProgressEvent).where(ProgressEvent.profile_id == profile["profile_id"])),
                }
                if remaining or any(child_counts.values()):
                    raise RuntimeError("Profile deletion left personal data behind")
            results["profile_deletion_cascade"] = {"passed": True, "before": deleted_profile_counts, "after": child_counts}
    finally:
        if cleanup_profiles:
            with SessionLocal.begin() as session:
                for leftover_id, _leftover_token in cleanup_profiles:
                    leftover = session.get(StudentProfile, leftover_id)
                    if leftover is not None:
                        session.delete(leftover)

    openapi = app.openapi()
    http_methods = {"get", "post", "put", "patch", "delete", "options", "head", "trace"}
    endpoint_count = sum(1 for path_item in openapi["paths"].values()
                         for method in path_item if method.lower() in http_methods)
    result = {
        "generated_at_utc": datetime.now(timezone.utc).isoformat(),
        "database": {"dialect": "postgresql", "server_version": " ".join(database_version.split(" ")[0:2]),
                     "migration_revision": migration_revision, "migration_table_present": bool(migrated),
                     "application_tables": application_tables, "public_tables": public_tables},
        "api_endpoint_count": endpoint_count,
        "application_version": app.version,
        "validation": {"passed": all(value.get("passed") for value in results.values()),
                       "checks": results},
        "profile_token_storage": "SHA-256 token hash only",
        "deletion_policy": "profile and associated personal records deleted; verified by database queries",
        "shap_runtime": {key: app.state.shap_status.get(key) for key in
                          ("available", "method", "status", "additivity_verified", "max_additivity_error", "reason")
                          if key in app.state.shap_status},
    }
    (output_dir / "phase9_report.json").write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
    markdown = ["# SkillGap Phase 9 Backend Validation", "",
        f"- Generated: {result['generated_at_utc']}",
        f"- API endpoint count: {endpoint_count}",
        f"- Database: {result['database']['server_version']}; Alembic revision `{migration_revision}`",
        f"- Application tables ({len(application_tables)}): {', '.join(application_tables)}",
        f"- Migration table present: {bool(migrated)}",
        f"- End-to-end checks: {sum(v.get('passed', False) for v in results.values())}/{len(results)} passed",
        f"- SHAP runtime: {'available' if result['shap_runtime']['available'] else 'unavailable'} ({result['shap_runtime']['method']})",
        "", "| Check | Status |", "|---|---|"]
    markdown.extend(f"| {name} | {'PASS' if value.get('passed') else 'FAIL'} |" for name, value in results.items())
    (output_dir / "phase9_report.md").write_text("\n".join(markdown) + "\n", encoding="utf-8")
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output-dir", type=Path, default=Path("reports/backend"))
    args = parser.parse_args()
    result = run_demo(args.output_dir)
    print(json.dumps({"passed": result["validation"]["passed"],
                      "checks": len(result["validation"]["checks"]),
                      "api_endpoint_count": result["api_endpoint_count"]}, indent=2))


if __name__ == "__main__":
    main()
