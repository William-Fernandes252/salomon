"""Create Workspace-RLS real_estate_underwritings table."""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0002_real_estate_underwritings"
down_revision: str | Sequence[str] | None = "0001_workspace_rls_fii_audits"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_WORKSPACE_MATCH_EXPR = (
    "workspace_id = NULLIF(current_setting('app.current_workspace_id', true), '')::uuid"
)


def upgrade() -> None:
    op.create_table(
        "real_estate_underwritings",
        sa.Column("underwriting_id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column(
            "workspace_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("workspaces.workspace_id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("name", sa.Text(), nullable=False),
        sa.Column("city", sa.Text(), nullable=True),
        sa.Column("property_segment", sa.String(length=32), nullable=True),
        sa.Column("purchase_price_brl", sa.Numeric(18, 2), nullable=False),
        sa.Column("amortization_system", sa.String(length=16), nullable=False),
        sa.Column("holding_period_years", sa.Integer(), nullable=False),
        sa.Column("property_real_net_irr_pct", sa.Numeric(12, 4), nullable=True),
        sa.Column("tesouro_real_net_irr_pct", sa.Numeric(12, 4), nullable=True),
        sa.Column("real_spread_vs_tesouro_pct", sa.Numeric(12, 4), nullable=True),
        sa.Column("inputs_payload", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column(
            "benchmark_provenance_payload",
            postgresql.JSONB(astext_type=sa.Text()),
            nullable=False,
        ),
        sa.Column("result_payload", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("warnings_payload", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("calculation_hash", sa.String(length=64), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("now()"),
        ),
    )
    op.create_index(
        "ix_real_estate_underwritings_ws_created",
        "real_estate_underwritings",
        ["workspace_id", "created_at"],
    )
    op.execute("ALTER TABLE real_estate_underwritings ENABLE ROW LEVEL SECURITY;")
    op.execute("ALTER TABLE real_estate_underwritings FORCE ROW LEVEL SECURITY;")
    op.execute("GRANT SELECT, INSERT, UPDATE, DELETE ON real_estate_underwritings TO salomon_app;")
    op.execute(
        "CREATE POLICY real_estate_underwritings_workspace_isolation ON real_estate_underwritings "
        f"USING ({_WORKSPACE_MATCH_EXPR}) "
        f"WITH CHECK ({_WORKSPACE_MATCH_EXPR});"
    )


def downgrade() -> None:
    op.drop_table("real_estate_underwritings")
