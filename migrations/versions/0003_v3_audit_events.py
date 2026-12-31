"""Add append-only hash-chained V3 audit events."""
from alembic import op
import sqlalchemy as sa
from sqlalchemy import inspect

revision = "0003_v3_audit_events"
down_revision = "0002_workspace_invitations"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    if "v3_audit_events" not in inspect(bind).get_table_names():
        op.create_table(
            "v3_audit_events",
            sa.Column("id", sa.Integer(), primary_key=True),
            sa.Column("workspace_id", sa.Integer(), sa.ForeignKey("workspaces.id", ondelete="CASCADE"), nullable=False),
            sa.Column("sequence", sa.Integer(), nullable=False),
            sa.Column("actor_user_id", sa.Integer(), sa.ForeignKey("users.id")),
            sa.Column("event_type", sa.String(length=100), nullable=False),
            sa.Column("entity_type", sa.String(length=80), nullable=False),
            sa.Column("entity_id", sa.Integer()),
            sa.Column("payload", sa.JSON(), nullable=False),
            sa.Column("payload_hash", sa.String(length=64), nullable=False),
            sa.Column("previous_hash", sa.String(length=64), nullable=False),
            sa.Column("event_hash", sa.String(length=64), nullable=False, unique=True),
            sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
            sa.UniqueConstraint("workspace_id", "sequence", name="uq_v3_audit_workspace_sequence"),
        )
        op.create_index("ix_v3_audit_workspace_created", "v3_audit_events", ["workspace_id", "created_at"])


def downgrade() -> None:
    bind = op.get_bind()
    if "v3_audit_events" in inspect(bind).get_table_names():
        op.drop_index("ix_v3_audit_workspace_created", table_name="v3_audit_events")
        op.drop_table("v3_audit_events")
