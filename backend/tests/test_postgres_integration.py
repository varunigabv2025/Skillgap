"""Tests that require the PostgreSQL service provisioned by CI."""

import hashlib
import os
from uuid import uuid4

import pytest
from sqlalchemy import func, select, text
from sqlalchemy.orm import sessionmaker

from backend.app.database import make_engine
from backend.app.models import SkillAssessment, StudentProfile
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
