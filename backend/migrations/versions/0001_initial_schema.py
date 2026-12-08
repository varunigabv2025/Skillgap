"""Create initial profile, assessment, prediction, roadmap, and progress tables."""
from alembic import op

from backend.app.database import Base
from backend.app import models  # noqa: F401

revision = "0001_initial_schema"
down_revision = None
branch_labels = None
depends_on = None


def upgrade():
    Base.metadata.create_all(bind=op.get_bind(), checkfirst=True)


def downgrade():
    # This is the initial migration. It only drops tables owned by this schema.
    Base.metadata.drop_all(bind=op.get_bind(), checkfirst=True)
