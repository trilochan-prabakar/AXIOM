"""Create V3 tables and extend legacy V1/V2 rows with nullable workspace ownership."""
from alembic import op
import sqlalchemy as sa
from sqlalchemy import inspect
from answerpatch.models import Base

revision = "0001_v3_foundation"
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    Base.metadata.create_all(bind=bind)
    inspector = inspect(bind)
    # create_all deliberately does not mutate pre-existing V1/V2 tables. Add the
    # ownership columns as nullable so old single-user data remains readable.
    for table in ("documents", "answers"):
        if table in inspector.get_table_names() and "workspace_id" not in {
            column["name"] for column in inspector.get_columns(table)
        }:
            with op.batch_alter_table(table) as batch:
                batch.add_column(sa.Column("workspace_id", sa.Integer(), nullable=True))
                batch.create_foreign_key(
                    f"fk_{table}_workspace_id_workspaces", "workspaces",
                    ["workspace_id"], ["id"]
                )


def downgrade() -> None:
    bind = op.get_bind()
    inspector = inspect(bind)
    for table in ("documents", "answers"):
        if table in inspector.get_table_names() and "workspace_id" in {
            column["name"] for column in inspector.get_columns(table)
        }:
            with op.batch_alter_table(table) as batch:
                batch.drop_constraint(f"fk_{table}_workspace_id_workspaces", type_="foreignkey")
                batch.drop_column("workspace_id")
    Base.metadata.drop_all(bind=bind)
