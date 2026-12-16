"""Narrow SOLID infrastructure ports shared across MIT core and optional ee/ adapters."""

from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal
from typing import Literal, Protocol

from salomon_core.fii import (
    ExtractionUsageTelemetry,
    FIIExtractedReport,
    FIIMonthlyAuditRecord,
    FIIMonthlyAuditSummary,
)


@dataclass(frozen=True, slots=True)
class ParsedBlock:
    """Single text block extracted from a PDF page with normalized top-left bounding box."""

    page_number: int
    text: str
    bbox: tuple[float, float, float, float]


@dataclass(frozen=True, slots=True)
class ParsedTable:
    """Structured table extracted from a PDF page with normalized top-left bounding box."""

    page_number: int
    rows: tuple[tuple[str, ...], ...]
    bbox: tuple[float, float, float, float]


@dataclass(frozen=True, slots=True)
class ParsedDocument:
    """Canonical parser output consumed by the 2-phase grounding pipeline and PDF overlay."""

    parser_name: str
    file_name: str
    page_count: int
    blocks: tuple[ParsedBlock, ...]
    tables: tuple[ParsedTable, ...]


class DocumentParser(Protocol):
    """Port for pluggable PDF layout, table, and bounding-box extraction."""

    @property
    def parser_name(self) -> str: ...

    def parse_pdf(self, pdf_bytes: bytes, *, file_name: str) -> ParsedDocument: ...


class DocumentStore(Protocol):
    """Port for S3-compatible object storage (RustFS locally, Amazon S3 on AWS)."""

    async def put_bytes(self, key: str, data: bytes, *, content_type: str) -> None: ...

    async def get_bytes(self, key: str) -> bytes: ...

    async def exists(self, key: str) -> bool: ...


@dataclass(frozen=True, slots=True)
class AuthenticatedMember:
    """Authenticated Member bound to an active Workspace for RLS enforcement."""

    member_id: str
    workspace_id: str
    role: Literal["owner", "member", "viewer"]


class AuthProvider(Protocol):
    """Port for OIDC/JWT (SaaS / multi-user) and local_single_user (self-hosted) auth."""

    async def authenticate(self, authorization_header: str | None) -> AuthenticatedMember: ...


@dataclass(frozen=True, slots=True)
class WorkspaceQuotaDecision:
    """Result of checking a Workspace's LLM inference credentials and budget ceiling."""

    allowed: bool
    api_key: str | None
    remaining_budget_usd: Decimal | None
    reason: str | None = None


class CredentialProvider(Protocol):
    """Port for workspace-scoped Anthropic/Bedrock credentials and monthly spend quotas."""

    async def resolve_inference_access(
        self, workspace_id: str, *, estimated_cost_usd: Decimal
    ) -> WorkspaceQuotaDecision: ...


@dataclass(frozen=True, slots=True)
class FIIExtractionOutcome:
    """Result returned by a 2-phase grounded FII report extractor."""

    report: FIIExtractedReport
    usage: ExtractionUsageTelemetry


class FIIAuditExtractor(Protocol):
    """Port for extracting a grounded FIIExtractedReport from a PDF and parsed layout."""

    async def extract_fii_report(
        self,
        *,
        pdf_bytes: bytes,
        file_name: str,
        document_sha256: str,
        parsed_document: ParsedDocument,
    ) -> FIIExtractionOutcome: ...


@dataclass(frozen=True, slots=True)
class StoredExtraction:
    """Cached extraction record keyed by (workspace_id, document_sha256)."""

    extraction_id: str
    workspace_id: str
    document_sha256: str
    file_name: str
    page_count: int
    parser_name: str
    report: FIIExtractedReport
    created_at: datetime


@dataclass(frozen=True, slots=True)
class PrivateDocumentMeta:
    """Metadata for a Workspace-scoped Private Document stored in object storage."""

    workspace_id: str
    document_sha256: str
    file_name: str
    s3_key: str
    size_bytes: int
    page_count: int
    parser_name: str
    created_at: datetime


class FIIAuditRepository(Protocol):
    """Port for Workspace-RLS-scoped persistence of FII audits and private documents."""

    async def get_cached_extraction(
        self, workspace_id: str, document_sha256: str
    ) -> StoredExtraction | None: ...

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
    ) -> StoredExtraction: ...

    async def record_agent_run_audit(
        self,
        *,
        workspace_id: str,
        workflow_name: str,
        usage: ExtractionUsageTelemetry,
        failure_taxonomy: str | None = None,
    ) -> None: ...

    async def save_audit(self, record: FIIMonthlyAuditRecord) -> FIIMonthlyAuditRecord: ...

    async def get_audit(self, workspace_id: str, audit_id: str) -> FIIMonthlyAuditRecord | None: ...

    async def list_audits(
        self, workspace_id: str, *, limit: int = 50
    ) -> list[FIIMonthlyAuditSummary]: ...

    async def get_private_document(
        self, workspace_id: str, document_sha256: str
    ) -> PrivateDocumentMeta | None: ...
