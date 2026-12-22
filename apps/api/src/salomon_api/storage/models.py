"""SQLAlchemy 2.0 ORM models matching Alembic migration 0001."""

from __future__ import annotations

import uuid
from datetime import datetime
from decimal import Decimal
from typing import Any

from sqlalchemy import (
    BigInteger,
    Boolean,
    DateTime,
    ForeignKey,
    Integer,
    Numeric,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column


class Base(DeclarativeBase):
    """Declarative base for Salomon PostgreSQL tables."""


class WorkspaceRow(Base):
    __tablename__ = "workspaces"

    workspace_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True)
    name: Mapped[str] = mapped_column(Text, nullable=False)
    plan_tier: Mapped[str] = mapped_column(String(32), nullable=False, default="free")
    monthly_budget_usd: Mapped[Decimal] = mapped_column(
        Numeric(12, 4), nullable=False, default=Decimal("25.0000")
    )
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)


class PrivateDocumentRow(Base):
    __tablename__ = "private_documents"

    workspace_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("workspaces.workspace_id", ondelete="CASCADE"),
        primary_key=True,
    )
    document_sha256: Mapped[str] = mapped_column(String(64), primary_key=True)
    file_name: Mapped[str] = mapped_column(Text, nullable=False)
    s3_key: Mapped[str] = mapped_column(Text, nullable=False)
    size_bytes: Mapped[int] = mapped_column(BigInteger, nullable=False)
    page_count: Mapped[int] = mapped_column(Integer, nullable=False)
    parser_name: Mapped[str] = mapped_column(String(32), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)


class FIIReportExtractionRow(Base):
    __tablename__ = "fii_report_extractions"
    __table_args__ = (
        UniqueConstraint("workspace_id", "document_sha256", name="uq_fii_extraction_ws_sha"),
    )

    extraction_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True)
    workspace_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("workspaces.workspace_id", ondelete="CASCADE"),
        nullable=False,
    )
    document_sha256: Mapped[str] = mapped_column(String(64), nullable=False)
    file_name: Mapped[str] = mapped_column(Text, nullable=False)
    page_count: Mapped[int] = mapped_column(Integer, nullable=False)
    parser_name: Mapped[str] = mapped_column(String(32), nullable=False)
    ticker: Mapped[str] = mapped_column(String(16), nullable=False)
    fund_name: Mapped[str] = mapped_column(Text, nullable=False)
    segment: Mapped[str] = mapped_column(String(32), nullable=False)
    reference_month: Mapped[str] = mapped_column(String(7), nullable=False)
    extracted_payload: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)


class CitationAnchorRow(Base):
    __tablename__ = "citation_anchors"

    anchor_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True)
    workspace_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("workspaces.workspace_id", ondelete="CASCADE"), nullable=True
    )
    document_sha256: Mapped[str] = mapped_column(String(64), nullable=False)
    visibility: Mapped[str] = mapped_column(String(32), nullable=False)
    file_name: Mapped[str] = mapped_column(Text, nullable=False)
    page_number: Mapped[int] = mapped_column(Integer, nullable=False)
    cited_text: Mapped[str] = mapped_column(Text, nullable=False)
    bbox_coords: Mapped[list[float]] = mapped_column(JSONB, nullable=False)
    bbox_precision: Mapped[str] = mapped_column(String(32), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)


class FIIMonthlyAuditRow(Base):
    __tablename__ = "fii_monthly_audits"

    audit_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True)
    workspace_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("workspaces.workspace_id", ondelete="CASCADE"),
        nullable=False,
    )
    extraction_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("fii_report_extractions.extraction_id", ondelete="CASCADE"),
        nullable=False,
    )
    document_sha256: Mapped[str] = mapped_column(String(64), nullable=False)
    file_name: Mapped[str] = mapped_column(Text, nullable=False)
    page_count: Mapped[int] = mapped_column(Integer, nullable=False)
    parser_name: Mapped[str] = mapped_column(String(32), nullable=False)
    extraction_cache_hit: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    ticker: Mapped[str] = mapped_column(String(16), nullable=False)
    fund_name: Mapped[str] = mapped_column(Text, nullable=False)
    segment: Mapped[str] = mapped_column(String(32), nullable=False)
    reference_month: Mapped[str] = mapped_column(String(7), nullable=False)
    price_source: Mapped[str] = mapped_column(String(32), nullable=False)
    effective_share_price_brl: Mapped[Decimal | None] = mapped_column(Numeric(18, 4), nullable=True)
    verification_payload: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False)
    calculation_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)


class AgentRunAuditRow(Base):
    __tablename__ = "agent_runs_audit"

    run_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True)
    workspace_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("workspaces.workspace_id", ondelete="CASCADE"),
        nullable=False,
    )
    workflow_name: Mapped[str] = mapped_column(String(64), nullable=False)
    model_id: Mapped[str] = mapped_column(String(64), nullable=False)
    input_tokens: Mapped[int] = mapped_column(Integer, nullable=False)
    output_tokens: Mapped[int] = mapped_column(Integer, nullable=False)
    cache_write_tokens: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    cache_read_tokens: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    estimated_cost_usd: Mapped[Decimal] = mapped_column(Numeric(12, 6), nullable=False)
    failure_taxonomy: Mapped[str | None] = mapped_column(String(64), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)


class RealEstateUnderwritingRow(Base):
    __tablename__ = "real_estate_underwritings"

    underwriting_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True)
    workspace_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("workspaces.workspace_id", ondelete="CASCADE"),
        nullable=False,
    )
    name: Mapped[str] = mapped_column(Text, nullable=False)
    city: Mapped[str | None] = mapped_column(Text, nullable=True)
    property_segment: Mapped[str | None] = mapped_column(String(32), nullable=True)
    purchase_price_brl: Mapped[Decimal] = mapped_column(Numeric(18, 2), nullable=False)
    amortization_system: Mapped[str] = mapped_column(String(16), nullable=False)
    holding_period_years: Mapped[int] = mapped_column(Integer, nullable=False)
    property_real_net_irr_pct: Mapped[Decimal | None] = mapped_column(Numeric(12, 4), nullable=True)
    tesouro_real_net_irr_pct: Mapped[Decimal | None] = mapped_column(Numeric(12, 4), nullable=True)
    real_spread_vs_tesouro_pct: Mapped[Decimal | None] = mapped_column(
        Numeric(12, 4), nullable=True
    )
    inputs_payload: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False)
    benchmark_provenance_payload: Mapped[list[dict[str, Any]]] = mapped_column(
        JSONB, nullable=False
    )
    result_payload: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False)
    warnings_payload: Mapped[list[str]] = mapped_column(JSONB, nullable=False)
    calculation_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
