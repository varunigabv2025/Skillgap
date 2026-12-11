"""Tests that require the PostgreSQL service provisioned by CI."""

import hashlib
import os
from contextlib import asynccontextmanager
from uuid import uuid4
from concurrent.futures import ThreadPoolExecutor

import pytest
from sqlalchemy.exc import IntegrityError, SQLAlchemyError
from sqlalchemy import func, select, text
from sqlalchemy.orm import sessionmaker
from fastapi.testclient import TestClient

from backend.app.database import get_db, make_engine
from backend.app.main import create_app
from backend.app.models import (CareerGoal, CareerPrediction, LearningRoadmap, ProgressEvent,
                                RoadmapRevision, RoadmapTask, SkillAssessment, SkillGapAnalysis,
                                StudentProfile)
from backend.app.security import issue_profile_token


pytestmark = pytest.mark.skipif(
    not os.environ.get("SKILLGAP_TEST_DATABASE_URL"),
    reason="PostgreSQL integration service is not configured",
)
test_engine = make_engine(os.environ["SKILLGAP_TEST_DATABASE_URL"]) if os.environ.get("SKILLGAP_TEST_DATABASE_URL") else None
TestSession = sessionmaker(bind=test_engine, autoflush=False, expire_on_commit=False) if test_engine else None


def test_postgresql_connection_and_alembic_migration():
    with TestSession() as session:
        version = session.execute(text("SELECT version()")).scalar_one()
        assert "PostgreSQL" in version
        assert session.execute(text("SELECT to_regclass('public.alembic_version')")).scalar_one() == "alembic_version"
        assert session.execute(text("SELECT version_num FROM alembic_version")).scalar_one() == "0001_initial_schema"
        tables = set(session.execute(text(
            "SELECT table_name FROM information_schema.tables WHERE table_schema='public'"
        )).scalars())
    assert {"student_profiles", "skill_assessments", "learning_roadmaps", "roadmap_tasks",
            "progress_events", "alembic_version"} <= tables


def test_profile_token_hash_and_personal_data_cascade_on_postgresql():
    profile_id = str(uuid4())
    token, token_hash = issue_profile_token()
    try:
        with TestSession.begin() as session:
            session.add(StudentProfile(profile_id=profile_id, display_name="integration test", token_hash=token_hash))
            session.add(SkillAssessment(profile_id=profile_id, skill_id="python", proficiency=40, source="integration"))

        with TestSession() as session:
            profile = session.get(StudentProfile, profile_id)
            assert profile is not None
            assert profile.token_hash == hashlib.sha256(token.encode()).hexdigest()
            assert profile.token_hash != token
            assert session.scalar(select(func.count()).select_from(SkillAssessment).where(
                SkillAssessment.profile_id == profile_id)) == 1

        with TestSession.begin() as session:
            session.delete(session.get(StudentProfile, profile_id))

        with TestSession() as session:
            assert session.get(StudentProfile, profile_id) is None
            assert session.scalar(select(func.count()).select_from(SkillAssessment).where(
                SkillAssessment.profile_id == profile_id)) == 0
    finally:
        with TestSession.begin() as session:
            profile = session.get(StudentProfile, profile_id)
            if profile is not None:
                session.delete(profile)


def test_postgresql_transaction_rollback_and_session_recovery():
    profile_id = str(uuid4())
    _token, hashed = issue_profile_token()
    with TestSession.begin() as session:
        session.add(StudentProfile(profile_id=profile_id, display_name="synthetic rollback case", token_hash=hashed))
    try:
        with TestSession() as session:
            session.add(SkillAssessment(profile_id=profile_id, skill_id="python", proficiency=101, source="test"))
            with pytest.raises(IntegrityError):
                session.flush()
            session.rollback()
            assert session.scalar(select(func.count()).select_from(SkillAssessment).where(
                SkillAssessment.profile_id == profile_id)) == 0
            session.add(SkillAssessment(profile_id=profile_id, skill_id="python", proficiency=0, source="test"))
            session.commit()
        with TestSession() as session:
            rows = session.scalars(select(SkillAssessment).where(SkillAssessment.profile_id == profile_id)).all()
            assert len(rows) == 1 and rows[0].proficiency == 0
    finally:
        with TestSession.begin() as session:
            profile = session.get(StudentProfile, profile_id)
            if profile is not None:
                session.delete(profile)


def test_postgresql_concurrent_assessments_preserve_all_events():
    profile_id = str(uuid4())
    _, hashed = issue_profile_token()
    with TestSession.begin() as session:
        session.add(StudentProfile(profile_id=profile_id, display_name="synthetic concurrent case", token_hash=hashed))

    def insert(score):
        with TestSession.begin() as session:
            session.add(SkillAssessment(profile_id=profile_id, skill_id="python", proficiency=score, source="concurrency_test"))

    try:
        with ThreadPoolExecutor(max_workers=4) as executor:
            list(executor.map(insert, range(8)))
        with TestSession() as session:
            assert session.scalar(select(func.count()).select_from(SkillAssessment).where(
                SkillAssessment.profile_id == profile_id)) == 8
    finally:
        with TestSession.begin() as session:
            profile = session.get(StudentProfile, profile_id)
            if profile is not None:
                session.delete(profile)


def test_postgresql_foreign_key_unique_and_check_constraints():
    profile_id, roadmap_id = str(uuid4()), str(uuid4())
    _, hashed = issue_profile_token()
    with TestSession.begin() as session:
        session.add(StudentProfile(profile_id=profile_id, display_name="synthetic constraints case", token_hash=hashed))
        session.add(LearningRoadmap(roadmap_id=roadmap_id, profile_id=profile_id, weekly_capacity_hours=4,
                                    target_career="Data Scientist", snapshot={"tasks": []}))

    try:
        with TestSession() as session:
            session.add(SkillAssessment(profile_id=str(uuid4()), skill_id="python", proficiency=30, source="test"))
            with pytest.raises(IntegrityError):
                session.flush()
            session.rollback()

            session.add(LearningRoadmap(profile_id=profile_id, weekly_capacity_hours=0,
                target_career="Data Scientist", snapshot={"tasks": []}))
            with pytest.raises(IntegrityError):
                session.flush()
            session.rollback()

            session.add(RoadmapTask(roadmap_id=roadmap_id, task_type="learning", skill_id="python",
                title="Synthetic first task", task_order=0, payload={}))
            session.flush()
            session.add(RoadmapTask(roadmap_id=roadmap_id, task_type="learning", skill_id="sql",
                title="Synthetic duplicate order", task_order=0, payload={}))
            with pytest.raises(IntegrityError):
                session.flush()
            session.rollback()
        with TestSession() as session:
            assert session.get(LearningRoadmap, roadmap_id) is not None
            assert session.scalar(select(func.count()).select_from(RoadmapTask).where(
                RoadmapTask.roadmap_id == roadmap_id)) == 0
    finally:
        with TestSession.begin() as session:
            profile = session.get(StudentProfile, profile_id)
            if profile is not None:
                session.delete(profile)


def test_postgresql_assessment_and_roadmap_revision_history_are_persisted():
    profile_id, roadmap_id = str(uuid4()), str(uuid4())
    _, hashed = issue_profile_token()
    with TestSession.begin() as session:
        session.add(StudentProfile(profile_id=profile_id, display_name="synthetic history case", token_hash=hashed))
        session.flush()
        session.add(LearningRoadmap(roadmap_id=roadmap_id, profile_id=profile_id, weekly_capacity_hours=4,
                                    target_career="Data Scientist", snapshot={"tasks": []}))
        session.flush()
        session.add_all([
            SkillAssessment(profile_id=profile_id, skill_id="python", proficiency=20, source="self_report"),
            SkillAssessment(profile_id=profile_id, skill_id="python", proficiency=35, source="reassessment"),
            RoadmapRevision(roadmap_id=roadmap_id, previous_version=1, new_version=2,
                            reason="synthetic regression", summary={"skill_id": "python", "proficiency": 35}),
        ])
    try:
        with TestSession() as session:
            assessments = session.scalars(select(SkillAssessment).where(
                SkillAssessment.profile_id == profile_id).order_by(SkillAssessment.assessed_at)).all()
            revisions = session.scalars(select(RoadmapRevision).where(
                RoadmapRevision.roadmap_id == roadmap_id)).all()
            assert [row.proficiency for row in assessments] == [20, 35]
            assert [(row.previous_version, row.new_version) for row in revisions] == [(1, 2)]
    finally:
        with TestSession.begin() as session:
            profile = session.get(StudentProfile, profile_id)
            if profile is not None:
                session.delete(profile)


def test_postgresql_task_conflict_revision_history_and_stale_task_handling():
    from backend.app.services.intelligence import load_static

    app = create_app()

    @asynccontextmanager
    async def test_lifespan(application):
        application.state.data = load_static(application.state.settings)
        application.state.model = None
        application.state.model_metadata = None
        yield

    app.router.lifespan_context = test_lifespan

    def override_database():
        session = TestSession()
        try:
            yield session
        except Exception:
            session.rollback()
            raise
        finally:
            session.close()

    app.dependency_overrides[get_db] = override_database
    profile_id = None
    token = None
    try:
        with TestClient(app, raise_server_exceptions=False) as client:
            created = client.post("/api/v1/profiles", json={"display_name": "synthetic PostgreSQL workflow"})
            assert created.status_code == 201
            profile_id, token = created.json()["profile_id"], created.json()["access_token"]
            headers = {"X-Profile-Token": token}
            skills = client.get("/api/v1/skills").json()["items"]
            assert client.put(f"/api/v1/profiles/{profile_id}/assessments", headers=headers,
                              json={"skills": {skill: 0 for skill in skills}}).status_code == 200
            roadmap_response = client.post("/api/v1/roadmaps", headers=headers,
                json={"profile_id": profile_id, "career": "Data Scientist", "weekly_hours": 4})
            assert roadmap_response.status_code == 201
            roadmap_id = roadmap_response.json()["roadmap_id"]
            task = next((row for row in roadmap_response.json()["tasks"]
                         if row["status"] in {"available", "assessment_required"}), None)
            assert task is not None, "synthetic roadmap should expose at least one actionable task"
            old_task_id = task["task_id"]
            task_path = f"/api/v1/roadmaps/{roadmap_id}/tasks/{old_task_id}"
            assert client.patch(task_path, headers=headers, json={"status": "in_progress"}).status_code == 200
            assert client.patch(task_path, headers=headers, json={"status": "in_progress"}).status_code == 409

            with TestSession() as session:
                changes = session.scalars(select(ProgressEvent).where(
                    ProgressEvent.roadmap_id == roadmap_id,
                    ProgressEvent.event_type == "task_status_changed")).all()
                assert sum(event.payload.get("to") == "in_progress" for event in changes) == 1

            revised = client.post(f"/api/v1/roadmaps/{roadmap_id}/revise", headers=headers,
                                  json={"skill_id": "python", "proficiency": 35})
            assert revised.status_code == 200
            assert revised.json()["version"] == 2
            stale = client.patch(task_path, headers=headers, json={"status": "completed"})
            assert stale.status_code == 404
            revisions = client.get(f"/api/v1/roadmaps/{roadmap_id}/revisions", headers=headers)
            assert revisions.status_code == 200
            assert [(item["previous_version"], item["new_version"]) for item in revisions.json()["items"]] == [(1, 2)]
            with TestSession() as session:
                assert session.get(RoadmapTask, old_task_id) is None
                assert session.scalar(select(func.count()).select_from(RoadmapRevision).where(
                    RoadmapRevision.roadmap_id == roadmap_id)) == 1
    finally:
        if profile_id:
            with TestSession.begin() as session:
                profile = session.get(StudentProfile, profile_id)
                if profile is not None:
                    session.delete(profile)


def test_postgresql_profile_deletion_cascades_across_personal_record_types():
    profile_id = str(uuid4())
    roadmap_id = str(uuid4())
    _, hashed = issue_profile_token()
    with TestSession.begin() as session:
        profile = StudentProfile(profile_id=profile_id, display_name="synthetic cascade case", token_hash=hashed)
        goal = CareerGoal(profile_id=profile_id, target_career="Data Scientist")
        roadmap = LearningRoadmap(roadmap_id=roadmap_id, profile_id=profile_id, weekly_capacity_hours=4, target_career="Data Scientist",
                                  snapshot={"tasks": []})
        session.add(profile)
        session.flush()
        session.add_all([goal, roadmap])
        session.flush()
        task = RoadmapTask(roadmap_id=roadmap_id, task_type="learning", skill_id="python",
                           title="Synthetic test task", task_order=0, payload={})
        session.add_all([task,
            SkillAssessment(profile_id=profile_id, skill_id="python", proficiency=25, source="test"),
            CareerPrediction(profile_id=profile_id, model_version="test", assessment_snapshot={},
                             predicted_profile="Data Scientist", class_scores=[]),
            SkillGapAnalysis(profile_id=profile_id, target_career="Data Scientist",
                             assessment_completeness=0, result={}),
            ProgressEvent(profile_id=profile_id, roadmap_id=roadmap.roadmap_id,
                          event_type="synthetic_test", payload={}),
            RoadmapRevision(roadmap_id=roadmap.roadmap_id, previous_version=1, new_version=2,
                            reason="synthetic test", summary={})])
        session.flush()
        task_id = task.task_id
        session.delete(profile)
    try:
        with TestSession() as session:
            for model in (StudentProfile, CareerGoal, SkillAssessment, CareerPrediction,
                          SkillGapAnalysis, ProgressEvent):
                count = session.scalar(select(func.count()).select_from(model).where(model.profile_id == profile_id))
                assert count == 0, model.__name__
            for model in (LearningRoadmap, RoadmapTask, RoadmapRevision):
                count = session.scalar(select(func.count()).select_from(model).where(model.roadmap_id == roadmap_id))
                assert count == 0, model.__name__
            assert session.get(RoadmapTask, task_id) is None
    finally:
        with TestSession.begin() as session:
            profile = session.get(StudentProfile, profile_id)
            if profile is not None:
                session.delete(profile)


def test_postgresql_unavailable_connection_fails_with_bounded_timeout():
    from backend.app.database import make_engine

    engine = make_engine("postgresql+psycopg://skillgap:skillgap@127.0.0.1:1/skillgap?connect_timeout=1")
    try:
        with pytest.raises(SQLAlchemyError):
            with engine.connect() as connection:
                connection.execute(text("SELECT 1"))
    finally:
        engine.dispose()
