"""Add signed V3 audit checkpoints."""
from alembic import op
import sqlalchemy as sa
from sqlalchemy import inspect

revision = "0004_v3_audit_checkpoints"
down_revision = "0003_v3_audit_events"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    if "v3_audit_checkpoints" not in inspect(bind).get_table_names():
        op.create_table(
            "v3_audit_checkpoints",
            sa.Column("id", sa.Integer(), primary_key=True),
            sa.Column("workspace_id", sa.Integer(), sa.ForeignKey("workspaces.id", ondelete="CASCADE"), nullable=False),
            sa.Column("sequence", sa.Integer(), nullable=False),
            sa.Column("chain_hash", sa.String(length=64), nullable=False),
            sa.Column("signature", sa.String(length=64), nullable=False),
            sa.Column("key_id", sa.String(length=100), nullable=False),
            sa.Column("external_reference", sa.String(length=500)),
            sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
            sa.UniqueConstraint("workspace_id", "sequence", name="uq_v3_checkpoint_workspace_sequence"),
        )
        op.create_index("ix_v3_checkpoint_workspace_created", "v3_audit_checkpoints", ["workspace_id", "created_at"])


def downgrade() -> None:
    bind = op.get_bind()
    if "v3_audit_checkpoints" in inspect(bind).get_table_names():
        op.drop_index("ix_v3_checkpoint_workspace_created", table_name="v3_audit_checkpoints")
        op.drop_table("v3_audit_checkpoints")
