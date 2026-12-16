"""PostgreSQL 16 RLS-enforced implementation of FIIAuditRepository."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime
from typing import cast

from sqlalchemy import delete, desc, select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from salomon_api.storage.db import workspace_session
from salomon_api.storage.models import (
    AgentRunAuditRow,
    CitationAnchorRow,
    FIIMonthlyAuditRow,
    FIIReportExtractionRow,
    PrivateDocumentRow,
)
from salomon_core.domain import GroundedMetric
from salomon_core.fii import (
    ExtractionUsageTelemetry,
    FIIExtractedReport,
    FIIMonthlyAuditRecord,
    FIIMonthlyAuditSummary,
    FIISegment,
    FIIYieldVerification,
)
from salomon_core.ports import PrivateDocumentMeta, StoredExtraction


def _iter_report_anchors(report: FIIExtractedReport) -> list[CitationAnchorRow]:
    rows: list[CitationAnchorRow] = []
    now = datetime.now(UTC)
    for field_name in type(report).model_fields:
        value = getattr(report, field_name)
        if isinstance(value, GroundedMetric):
            for anchor in value.citations:
                rows.append(
                    CitationAnchorRow(
                        anchor_id=uuid.uuid4(),
                        workspace_id=None,  # filled by caller
                        document_sha256=anchor.document_sha256,
                        visibility=anchor.visibility,
                        file_name=anchor.file_name,
                        page_number=anchor.page_number,
                        cited_text=anchor.cited_text,
                        bbox_coords=list(anchor.bbox_coords),
                        bbox_precision=anchor.bbox_precision,
                        created_at=now,
                    )
                )
    return rows


class PostgresFIIAuditRepository:
    """Stores and retrieves FII Monthly Audits under PostgreSQL FORCE ROW LEVEL SECURITY."""

    def __init__(self, session_factory: async_sessionmaker[AsyncSession]) -> None:
        self._session_factory = session_factory

    async def get_cached_extraction(
        self, workspace_id: str, document_sha256: str
    ) -> StoredExtraction | None:
        ws_uuid = uuid.UUID(workspace_id)
        async with workspace_session(self._session_factory, workspace_id) as session:
            stmt = select(FIIReportExtractionRow).where(
                FIIReportExtractionRow.workspace_id == ws_uuid,
                FIIReportExtractionRow.document_sha256 == document_sha256,
            )
            row = (await session.execute(stmt)).scalar_one_or_none()
            if row is None:
                return None
            return StoredExtraction(
                extraction_id=str(row.extraction_id),
                workspace_id=str(row.workspace_id),
                document_sha256=row.document_sha256,
                file_name=row.file_name,
                page_count=row.page_count,
                parser_name=row.parser_name,
                report=FIIExtractedReport.model_validate(row.extracted_payload),
                created_at=row.created_at,
            )

    async def save_private_document_and_extraction(
        self,
        *,
        workspace_id: str,
        document_sha256: str,
        file_name: str,
        s3_key: str,
        size_bytes: int,
        page_count: int,
        parser_name: str,
        report: FIIExtractedReport,
    ) -> StoredExtraction:
        ws_uuid = uuid.UUID(workspace_id)
        extraction_id = uuid.uuid4()
        now = datetime.now(UTC)
        payload = report.model_dump(mode="json")

        async with workspace_session(self._session_factory, workspace_id) as session:
            doc_stmt = (
                pg_insert(PrivateDocumentRow)
                .values(
                    workspace_id=ws_uuid,
                    document_sha256=document_sha256,
                    file_name=file_name,
                    s3_key=s3_key,
                    size_bytes=size_bytes,
                    page_count=page_count,
                    parser_name=parser_name,
                    created_at=now,
                )
                .on_conflict_do_update(
                    index_elements=["workspace_id", "document_sha256"],
                    set_={
                        "file_name": file_name,
                        "s3_key": s3_key,
                        "size_bytes": size_bytes,
                        "page_count": page_count,
                        "parser_name": parser_name,
                    },
                )
            )
            await session.execute(doc_stmt)

            ext_stmt = (
                pg_insert(FIIReportExtractionRow)
                .values(
                    extraction_id=extraction_id,
                    workspace_id=ws_uuid,
                    document_sha256=document_sha256,
                    file_name=file_name,
                    page_count=page_count,
                    parser_name=parser_name,
                    ticker=report.ticker,
                    fund_name=report.fund_name,
                    segment=report.segment,
                    reference_month=report.reference_month,
                    extracted_payload=payload,
                    created_at=now,
                )
                .on_conflict_do_update(
                    constraint="uq_fii_extraction_ws_sha",
                    set_={
                        "file_name": file_name,
                        "page_count": page_count,
                        "parser_name": parser_name,
                        "ticker": report.ticker,
                        "fund_name": report.fund_name,
                        "segment": report.segment,
                        "reference_month": report.reference_month,
                        "extracted_payload": payload,
                        "created_at": now,
                    },
                )
                .returning(FIIReportExtractionRow.extraction_id, FIIReportExtractionRow.created_at)
            )
            saved = (await session.execute(ext_stmt)).one()

            await session.execute(
                delete(CitationAnchorRow).where(
                    CitationAnchorRow.workspace_id == ws_uuid,
                    CitationAnchorRow.document_sha256 == document_sha256,
                )
            )
            anchor_rows = _iter_report_anchors(report)
            for anchor_row in anchor_rows:
                anchor_row.workspace_id = ws_uuid
                session.add(anchor_row)

            return StoredExtraction(
                extraction_id=str(saved.extraction_id),
                workspace_id=workspace_id,
                document_sha256=document_sha256,
                file_name=file_name,
                page_count=page_count,
                parser_name=parser_name,
                report=report,
                created_at=saved.created_at,
            )

    async def record_agent_run_audit(
        self,
        *,
        workspace_id: str,
        workflow_name: str,
        usage: ExtractionUsageTelemetry,
        failure_taxonomy: str | None = None,
    ) -> None:
        ws_uuid = uuid.UUID(workspace_id)
        async with workspace_session(self._session_factory, workspace_id) as session:
            session.add(
                AgentRunAuditRow(
                    run_id=uuid.uuid4(),
                    workspace_id=ws_uuid,
                    workflow_name=workflow_name,
                    model_id=usage.model_id,
                    input_tokens=usage.input_tokens,
                    output_tokens=usage.output_tokens,
                    cache_write_tokens=usage.cache_write_tokens,
                    cache_read_tokens=usage.cache_read_tokens,
                    estimated_cost_usd=usage.estimated_cost_usd,
                    failure_taxonomy=failure_taxonomy,
                    created_at=datetime.now(UTC),
                )
            )

    async def save_audit(self, record: FIIMonthlyAuditRecord) -> FIIMonthlyAuditRecord:
        ws_uuid = uuid.UUID(record.workspace_id)
        audit_uuid = uuid.UUID(record.audit_id)
        extraction_uuid = uuid.UUID(record.extraction_id)
        verification_json = record.verification.model_dump(mode="json")

        async with workspace_session(self._session_factory, record.workspace_id) as session:
            stmt = (
                pg_insert(FIIMonthlyAuditRow)
                .values(
                    audit_id=audit_uuid,
                    workspace_id=ws_uuid,
                    extraction_id=extraction_uuid,
                    document_sha256=record.document_sha256,
                    file_name=record.file_name,
                    page_count=record.page_count,
                    parser_name=record.parser_name,
                    extraction_cache_hit=record.extraction_cache_hit,
                    ticker=record.extracted_report.ticker,
                    fund_name=record.extracted_report.fund_name,
                    segment=record.extracted_report.segment,
                    reference_month=record.extracted_report.reference_month,
                    price_source=record.verification.price_source,
                    effective_share_price_brl=record.verification.effective_share_price_brl,
                    verification_payload=verification_json,
                    calculation_hash=record.verification.calculation_hash,
                    created_at=record.created_at,
                )
                .on_conflict_do_update(
                    index_elements=["audit_id"],
                    set_={
                        "price_source": record.verification.price_source,
                        "effective_share_price_brl": record.verification.effective_share_price_brl,
                        "verification_payload": verification_json,
                        "calculation_hash": record.verification.calculation_hash,
                    },
                )
            )
            await session.execute(stmt)
        return record

    async def get_audit(self, workspace_id: str, audit_id: str) -> FIIMonthlyAuditRecord | None:
        ws_uuid = uuid.UUID(workspace_id)
        try:
            audit_uuid = uuid.UUID(audit_id)
        except ValueError:
            return None

        async with workspace_session(self._session_factory, workspace_id) as session:
            stmt = (
                select(FIIMonthlyAuditRow, FIIReportExtractionRow.extracted_payload)
                .join(
                    FIIReportExtractionRow,
                    FIIMonthlyAuditRow.extraction_id == FIIReportExtractionRow.extraction_id,
                )
                .where(
                    FIIMonthlyAuditRow.workspace_id == ws_uuid,
                    FIIMonthlyAuditRow.audit_id == audit_uuid,
                )
            )
            row = (await session.execute(stmt)).one_or_none()
            if row is None:
                return None
            audit_row, extracted_payload = row
            return FIIMonthlyAuditRecord(
                audit_id=str(audit_row.audit_id),
                workspace_id=str(audit_row.workspace_id),
                extraction_id=str(audit_row.extraction_id),
                document_sha256=audit_row.document_sha256,
                file_name=audit_row.file_name,
                page_count=audit_row.page_count,
                parser_name=audit_row.parser_name,
                extraction_cache_hit=audit_row.extraction_cache_hit,
                extracted_report=FIIExtractedReport.model_validate(extracted_payload),
                verification=FIIYieldVerification.model_validate(audit_row.verification_payload),
                created_at=audit_row.created_at,
            )

    async def list_audits(
        self, workspace_id: str, *, limit: int = 50
    ) -> list[FIIMonthlyAuditSummary]:
        ws_uuid = uuid.UUID(workspace_id)
        async with workspace_session(self._session_factory, workspace_id) as session:
            stmt = (
                select(FIIMonthlyAuditRow)
                .where(FIIMonthlyAuditRow.workspace_id == ws_uuid)
                .order_by(desc(FIIMonthlyAuditRow.created_at))
                .limit(limit)
            )
            rows = (await session.execute(stmt)).scalars().all()
            summaries: list[FIIMonthlyAuditSummary] = []
            for row in rows:
                verif = FIIYieldVerification.model_validate(row.verification_payload)
                summaries.append(
                    FIIMonthlyAuditSummary(
                        audit_id=str(row.audit_id),
                        document_sha256=row.document_sha256,
                        file_name=row.file_name,
                        ticker=row.ticker,
                        fund_name=row.fund_name,
                        segment=cast(FIISegment, row.segment),
                        reference_month=row.reference_month,
                        yield_verification_status=verif.yield_verification_status,
                        monthly_recurring_yield_pct=verif.monthly_recurring_yield_pct,
                        monthly_headline_yield_pct=verif.monthly_headline_yield_pct,
                        distribution_coverage_ratio=verif.distribution_coverage_ratio,
                        created_at=row.created_at,
                    )
                )
            return summaries

    async def get_private_document(
        self, workspace_id: str, document_sha256: str
    ) -> PrivateDocumentMeta | None:
        ws_uuid = uuid.UUID(workspace_id)
        async with workspace_session(self._session_factory, workspace_id) as session:
            stmt = select(PrivateDocumentRow).where(
                PrivateDocumentRow.workspace_id == ws_uuid,
                PrivateDocumentRow.document_sha256 == document_sha256,
            )
            row = (await session.execute(stmt)).scalar_one_or_none()
            if row is None:
                return None
            return PrivateDocumentMeta(
                workspace_id=str(row.workspace_id),
                document_sha256=row.document_sha256,
                file_name=row.file_name,
                s3_key=row.s3_key,
                size_bytes=row.size_bytes,
                page_count=row.page_count,
                parser_name=row.parser_name,
                created_at=row.created_at,
            )
