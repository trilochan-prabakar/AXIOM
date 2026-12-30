"""Add secure workspace invitation tokens."""
from alembic import op
import sqlalchemy as sa
from sqlalchemy import inspect

revision = "0002_workspace_invitations"
down_revision = "0001_v3_foundation"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    if "workspace_invitations" not in inspect(bind).get_table_names():
        op.create_table(
            "workspace_invitations",
            sa.Column("id", sa.Integer(), primary_key=True),
            sa.Column("workspace_id", sa.Integer(), sa.ForeignKey("workspaces.id", ondelete="CASCADE"), nullable=False),
            sa.Column("email", sa.String(length=320), nullable=False),
            sa.Column("role", sa.String(length=20), nullable=False),
            sa.Column("token_hash", sa.String(length=64), nullable=False),
            sa.Column("created_by_user_id", sa.Integer(), sa.ForeignKey("users.id"), nullable=False),
            sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
            sa.Column("accepted_at", sa.DateTime(timezone=True)),
            sa.Column("revoked_at", sa.DateTime(timezone=True)),
            sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
            sa.UniqueConstraint("token_hash", name="uq_workspace_invitation_token_hash"),
        )
        op.create_index("ix_workspace_invitation_lookup", "workspace_invitations", ["workspace_id", "email"])


def downgrade() -> None:
    bind = op.get_bind()
    if "workspace_invitations" in inspect(bind).get_table_names():
        op.drop_index("ix_workspace_invitation_lookup", table_name="workspace_invitations")
        op.drop_table("workspace_invitations")
