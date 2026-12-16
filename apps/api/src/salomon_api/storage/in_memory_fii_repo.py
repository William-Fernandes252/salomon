"""Workspace-partitioned in-memory repository and object store for unit tests and dev."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime

from salomon_core.fii import (
    ExtractionUsageTelemetry,
    FIIExtractedReport,
    FIIMonthlyAuditRecord,
    FIIMonthlyAuditSummary,
)
from salomon_core.ports import PrivateDocumentMeta, StoredExtraction


class InMemoryDocumentStore:
    """In-memory DocumentStore preserving object keys."""

    def __init__(self) -> None:
        self._objects: dict[str, bytes] = {}

    async def put_bytes(self, key: str, data: bytes, *, content_type: str) -> None:
        _ = content_type
        self._objects[key] = data

    async def get_bytes(self, key: str) -> bytes:
        if key not in self._objects:
            msg = f"Object '{key}' not found in memory store."
            raise FileNotFoundError(msg)
        return self._objects[key]

    async def exists(self, key: str) -> bool:
        return key in self._objects


class InMemoryFIIAuditRepository:
    """In-memory FIIAuditRepository strictly partitioned by workspace_id."""

    def __init__(self) -> None:
        self._documents: dict[tuple[str, str], PrivateDocumentMeta] = {}
        self._extractions: dict[tuple[str, str], StoredExtraction] = {}
        self._audits: dict[tuple[str, str], FIIMonthlyAuditRecord] = {}
        self.run_audits: list[dict[str, object]] = []

    async def get_cached_extraction(
        self, workspace_id: str, document_sha256: str
    ) -> StoredExtraction | None:
        return self._extractions.get((workspace_id, document_sha256))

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
        now = datetime.now(UTC)
        self._documents[(workspace_id, document_sha256)] = PrivateDocumentMeta(
            workspace_id=workspace_id,
            document_sha256=document_sha256,
            file_name=file_name,
            s3_key=s3_key,
            size_bytes=size_bytes,
            page_count=page_count,
            parser_name=parser_name,
            created_at=now,
        )
        extraction = StoredExtraction(
            extraction_id=str(uuid.uuid4()),
            workspace_id=workspace_id,
            document_sha256=document_sha256,
            file_name=file_name,
            page_count=page_count,
            parser_name=parser_name,
            report=report,
            created_at=now,
        )
        self._extractions[(workspace_id, document_sha256)] = extraction
        return extraction

    async def record_agent_run_audit(
        self,
        *,
        workspace_id: str,
        workflow_name: str,
        usage: ExtractionUsageTelemetry,
        failure_taxonomy: str | None = None,
    ) -> None:
        self.run_audits.append(
            {
                "workspace_id": workspace_id,
                "workflow_name": workflow_name,
                "usage": usage,
                "failure_taxonomy": failure_taxonomy,
            }
        )

    async def save_audit(self, record: FIIMonthlyAuditRecord) -> FIIMonthlyAuditRecord:
        self._audits[(record.workspace_id, record.audit_id)] = record
        return record

    async def get_audit(self, workspace_id: str, audit_id: str) -> FIIMonthlyAuditRecord | None:
        return self._audits.get((workspace_id, audit_id))

    async def list_audits(
        self, workspace_id: str, *, limit: int = 50
    ) -> list[FIIMonthlyAuditSummary]:
        records = [rec for (ws, _), rec in self._audits.items() if ws == workspace_id]
        records.sort(key=lambda rec: rec.created_at, reverse=True)
        return [
            FIIMonthlyAuditSummary(
                audit_id=rec.audit_id,
                document_sha256=rec.document_sha256,
                file_name=rec.file_name,
                ticker=rec.extracted_report.ticker,
                fund_name=rec.extracted_report.fund_name,
                segment=rec.extracted_report.segment,
                reference_month=rec.extracted_report.reference_month,
                yield_verification_status=rec.verification.yield_verification_status,
                monthly_recurring_yield_pct=rec.verification.monthly_recurring_yield_pct,
                monthly_headline_yield_pct=rec.verification.monthly_headline_yield_pct,
                distribution_coverage_ratio=rec.verification.distribution_coverage_ratio,
                created_at=rec.created_at,
            )
            for rec in records[:limit]
        ]

    async def get_private_document(
        self, workspace_id: str, document_sha256: str
    ) -> PrivateDocumentMeta | None:
        return self._documents.get((workspace_id, document_sha256))
