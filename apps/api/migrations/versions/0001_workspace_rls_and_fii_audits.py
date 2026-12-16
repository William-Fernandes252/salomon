"""Create Workspace RLS tables, non-superuser role salomon_app, and FII audit schema."""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0001_workspace_rls_fii_audits"
down_revision: str | Sequence[str] | None = None
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_WORKSPACE_MATCH_EXPR = (
    "workspace_id = NULLIF(current_setting('app.current_workspace_id', true), '')::uuid"
)


def _enable_strict_workspace_rls(table_name: str) -> None:
    op.execute(f"ALTER TABLE {table_name} ENABLE ROW LEVEL SECURITY;")
    op.execute(f"ALTER TABLE {table_name} FORCE ROW LEVEL SECURITY;")
    op.execute(f"GRANT SELECT, INSERT, UPDATE, DELETE ON {table_name} TO salomon_app;")
    op.execute(
        f"CREATE POLICY {table_name}_workspace_isolation ON {table_name} "
        f"USING ({_WORKSPACE_MATCH_EXPR}) "
        f"WITH CHECK ({_WORKSPACE_MATCH_EXPR});"
    )


def upgrade() -> None:
    op.execute(
        """
        DO $$
        BEGIN
            IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'salomon_app') THEN
                CREATE ROLE salomon_app NOSUPERUSER NOCREATEDB NOCREATEROLE NOBYPASSRLS NOLOGIN;
            END IF;
        END
        $$;
        """
    )
    op.execute("GRANT USAGE ON SCHEMA public TO salomon_app;")

    op.create_table(
        "workspaces",
        sa.Column("workspace_id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("name", sa.Text(), nullable=False),
        sa.Column("plan_tier", sa.String(length=32), nullable=False, server_default="free"),
        sa.Column(
            "monthly_budget_usd",
            sa.Numeric(12, 4),
            nullable=False,
            server_default="25.0000",
        ),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("now()"),
        ),
    )
    op.execute(
        """
        INSERT INTO workspaces (workspace_id, name, plan_tier, monthly_budget_usd)
        VALUES ('00000000-0000-0000-0000-000000000001', 'Default Self-Hosted Workspace', 'self_hosted', 25.0000)
        ON CONFLICT (workspace_id) DO NOTHING;
        """
    )
    op.execute("ALTER TABLE workspaces ENABLE ROW LEVEL SECURITY;")
    op.execute("ALTER TABLE workspaces FORCE ROW LEVEL SECURITY;")
    op.execute("GRANT SELECT ON workspaces TO salomon_app;")
    op.execute(f"CREATE POLICY workspaces_isolation ON workspaces USING ({_WORKSPACE_MATCH_EXPR});")

    op.create_table(
        "private_documents",
        sa.Column(
            "workspace_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("workspaces.workspace_id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("document_sha256", sa.String(length=64), nullable=False),
        sa.Column("file_name", sa.Text(), nullable=False),
        sa.Column("s3_key", sa.Text(), nullable=False),
        sa.Column("size_bytes", sa.BigInteger(), nullable=False),
        sa.Column("page_count", sa.Integer(), nullable=False),
        sa.Column("parser_name", sa.String(length=32), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("now()"),
        ),
        sa.PrimaryKeyConstraint("workspace_id", "document_sha256"),
    )
    _enable_strict_workspace_rls("private_documents")

    op.create_table(
        "fii_report_extractions",
        sa.Column("extraction_id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column(
            "workspace_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("workspaces.workspace_id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("document_sha256", sa.String(length=64), nullable=False),
        sa.Column("file_name", sa.Text(), nullable=False),
        sa.Column("page_count", sa.Integer(), nullable=False),
        sa.Column("parser_name", sa.String(length=32), nullable=False),
        sa.Column("ticker", sa.String(length=16), nullable=False),
        sa.Column("fund_name", sa.Text(), nullable=False),
        sa.Column("segment", sa.String(length=32), nullable=False),
        sa.Column("reference_month", sa.String(length=7), nullable=False),
        sa.Column("extracted_payload", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("now()"),
        ),
        sa.UniqueConstraint("workspace_id", "document_sha256", name="uq_fii_extraction_ws_sha"),
    )
    _enable_strict_workspace_rls("fii_report_extractions")

    op.create_table(
        "citation_anchors",
        sa.Column("anchor_id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column(
            "workspace_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("workspaces.workspace_id", ondelete="CASCADE"),
            nullable=True,
        ),
        sa.Column("document_sha256", sa.String(length=64), nullable=False),
        sa.Column("visibility", sa.String(length=32), nullable=False),
        sa.Column("file_name", sa.Text(), nullable=False),
        sa.Column("page_number", sa.Integer(), nullable=False),
        sa.Column("cited_text", sa.Text(), nullable=False),
        sa.Column("bbox_coords", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("bbox_precision", sa.String(length=32), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("now()"),
        ),
    )
    op.create_index(
        "ix_citation_anchors_ws_sha", "citation_anchors", ["workspace_id", "document_sha256"]
    )
    op.execute("ALTER TABLE citation_anchors ENABLE ROW LEVEL SECURITY;")
    op.execute("ALTER TABLE citation_anchors FORCE ROW LEVEL SECURITY;")
    op.execute("GRANT SELECT, INSERT, UPDATE, DELETE ON citation_anchors TO salomon_app;")
    # Members (salomon_app) read public anchors plus their own Workspace's anchors, but can only
    # write `workspace_private` anchors for their own Workspace: they can never plant `public`
    # rows visible to other tenants. Public Filing anchors are written by the ETL worker through
    # the schema-owner connection, which gets its own explicit policy below because FORCE RLS
    # subjects the owner to RLS as well.
    op.execute(
        f"""
        CREATE POLICY citation_anchors_workspace_isolation ON citation_anchors
        FOR ALL TO salomon_app
        USING ({_WORKSPACE_MATCH_EXPR})
        WITH CHECK (({_WORKSPACE_MATCH_EXPR}) AND visibility = 'workspace_private');
        """
    )
    op.execute(
        """
        CREATE POLICY citation_anchors_public_read ON citation_anchors
        FOR SELECT TO salomon_app
        USING (visibility = 'public');
        """
    )
    op.execute(
        """
        CREATE POLICY citation_anchors_public_ingest ON citation_anchors
        FOR ALL TO CURRENT_USER
        USING (visibility = 'public' AND workspace_id IS NULL)
        WITH CHECK (visibility = 'public' AND workspace_id IS NULL);
        """
    )

    op.create_table(
        "fii_monthly_audits",
        sa.Column("audit_id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column(
            "workspace_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("workspaces.workspace_id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "extraction_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("fii_report_extractions.extraction_id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("document_sha256", sa.String(length=64), nullable=False),
        sa.Column("file_name", sa.Text(), nullable=False),
        sa.Column("page_count", sa.Integer(), nullable=False),
        sa.Column("parser_name", sa.String(length=32), nullable=False),
        sa.Column("extraction_cache_hit", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("ticker", sa.String(length=16), nullable=False),
        sa.Column("fund_name", sa.Text(), nullable=False),
        sa.Column("segment", sa.String(length=32), nullable=False),
        sa.Column("reference_month", sa.String(length=7), nullable=False),
        sa.Column("price_source", sa.String(length=32), nullable=False),
        sa.Column("effective_share_price_brl", sa.Numeric(18, 4), nullable=True),
        sa.Column("verification_payload", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("calculation_hash", sa.String(length=64), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("now()"),
        ),
    )
    op.create_index(
        "ix_fii_monthly_audits_ws_created", "fii_monthly_audits", ["workspace_id", "created_at"]
    )
    _enable_strict_workspace_rls("fii_monthly_audits")

    op.create_table(
        "agent_runs_audit",
        sa.Column("run_id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column(
            "workspace_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("workspaces.workspace_id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("workflow_name", sa.String(length=64), nullable=False),
        sa.Column("model_id", sa.String(length=64), nullable=False),
        sa.Column("input_tokens", sa.Integer(), nullable=False),
        sa.Column("output_tokens", sa.Integer(), nullable=False),
        sa.Column("cache_write_tokens", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("cache_read_tokens", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("estimated_cost_usd", sa.Numeric(12, 6), nullable=False),
        sa.Column("failure_taxonomy", sa.String(length=64), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("now()"),
        ),
    )
    _enable_strict_workspace_rls("agent_runs_audit")


def downgrade() -> None:
    for table in (
        "agent_runs_audit",
        "fii_monthly_audits",
        "citation_anchors",
        "fii_report_extractions",
        "private_documents",
        "workspaces",
    ):
        op.drop_table(table)
