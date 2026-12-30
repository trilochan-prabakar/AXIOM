"""Create V3 relational foundation, workspace security primitives and durable jobs."""
from alembic import op
from answerpatch.models import Base

revision = "0001_v3_foundation"
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    Base.metadata.create_all(bind=bind)


def downgrade() -> None:
    bind = op.get_bind()
    Base.metadata.drop_all(bind=bind)
