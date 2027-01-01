"""Associate evidence transitions with exact source-version pairs."""
from alembic import op
import sqlalchemy as sa
from sqlalchemy import inspect

revision = "0007_v4_evidence_source_versions"
down_revision = "0006_v4_occurrence_surface_text"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    columns = {column["name"] for column in inspect(bind).get_columns("v4_evidence_transitions")}
    if "previous_document_version_id" not in columns:
        op.add_column(
            "v4_evidence_transitions",
            sa.Column("previous_document_version_id", sa.Integer(), sa.ForeignKey("document_versions.id"), nullable=True),
        )
    if "current_document_version_id" not in columns:
        op.add_column(
            "v4_evidence_transitions",
            sa.Column("current_document_version_id", sa.Integer(), sa.ForeignKey("document_versions.id"), nullable=True),
        )
    indexes = {item["name"] for item in inspect(bind).get_indexes("v4_evidence_transitions")}
    if "ix_v4_evidence_transition_source_versions" not in indexes:
        op.create_index(
            "ix_v4_evidence_transition_source_versions",
            "v4_evidence_transitions",
            ["run_id", "previous_document_version_id", "current_document_version_id"],
        )


def downgrade() -> None:
    bind = op.get_bind()
    indexes = {item["name"] for item in inspect(bind).get_indexes("v4_evidence_transitions")}
    if "ix_v4_evidence_transition_source_versions" in indexes:
        op.drop_index("ix_v4_evidence_transition_source_versions", table_name="v4_evidence_transitions")
    columns = {column["name"] for column in inspect(bind).get_columns("v4_evidence_transitions")}
    if "current_document_version_id" in columns:
        op.drop_column("v4_evidence_transitions", "current_document_version_id")
    if "previous_document_version_id" in columns:
        op.drop_column("v4_evidence_transitions", "previous_document_version_id")
