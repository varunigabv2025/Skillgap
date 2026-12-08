from backend.app.database import Base
from backend.app.models import SkillAssessment


def test_expected_schema_tables_exist():
    expected = {"student_profiles", "skill_assessments", "career_goals", "career_predictions",
                "skill_gap_analyses", "learning_roadmaps", "roadmap_tasks", "task_dependencies",
                "progress_events", "roadmap_revisions"}
    assert expected <= set(Base.metadata.tables)


def test_skill_proficiency_check_constraint_exists():
    checks = {constraint.name for constraint in SkillAssessment.__table__.constraints}
    assert "ck_assessment_proficiency" in checks
