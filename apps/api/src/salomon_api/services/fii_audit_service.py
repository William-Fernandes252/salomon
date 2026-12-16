"""Application service orchestrating FII PDF parsing, 2-phase extraction, caching, and Rust verification."""

from __future__ import annotations

import hashlib
import uuid
from collections.abc import Callable
from datetime import UTC, datetime
from decimal import Decimal

import salomon_engine_py as engine
from salomon_core.domain import GroundedMetric
from salomon_core.fii import (
    FIIExtractedReport,
    FIIMonthlyAuditRecord,
    FIIMonthlyAuditSummary,
    FIIYieldVerification,
    PriceSource,
)
from salomon_core.ports import (
    CredentialProvider,
    DocumentStore,
    FIIAuditExtractor,
    FIIAuditRepository,
    PrivateDocumentMeta,
)
from salomon_core.settings import SalomonSettings
from salomon_parsing.registry import DocumentParserRegistry, create_default_registry


class InvalidPDFUploadError(ValueError):
    """Raised when an uploaded file fails PDF magic-header or size validation."""


class ExtractionNotConfiguredError(RuntimeError):
    """Raised when extraction is needed on cache miss without a configured FIIAuditExtractor."""


ExtractorFactory = Callable[[str], FIIAuditExtractor]

# Upper-bound estimate of one 2-phase extraction, passed to the CredentialProvider quota check.
_ESTIMATED_EXTRACTION_COST_USD = Decimal("0.50")


class AuditNotFoundError(LookupError):
    """Raised when an audit or Private Document does not exist in the active Workspace."""


def _metric_decimal(metric: GroundedMetric, *, default: Decimal = Decimal("0")) -> Decimal:
    return metric.value if metric.value is not None else default


def _optional_metric_decimal(metric: GroundedMetric) -> Decimal | None:
    return metric.value


def _resolve_effective_price(
    report: FIIExtractedReport,
    override_price: Decimal | None,
) -> tuple[Decimal | None, PriceSource]:
    if override_price is not None:
        return (override_price, "member_override")
    closing = report.closing_share_price_brl
    if closing.value is not None and closing.value > Decimal("0"):
        return (closing.value, "report_closing_price")
    return (None, "missing")


def _non_recurring_net_after_performance_fee(report: FIIExtractedReport) -> Decimal:
    """Folds the separately disclosed performance fee into the non-recurring net result.

    The extraction contract reports `performance_fee_brl` as a non-negative cost magnitude that is
    *excluded* from `non_recurring_net_result_brl`; the DRE reconciliation must deduct it.
    """
    return _metric_decimal(report.non_recurring_net_result_brl) - abs(
        _metric_decimal(report.performance_fee_brl)
    )


def verify_report_with_rust(
    report: FIIExtractedReport,
    *,
    reference_share_price_brl: Decimal | None,
) -> FIIYieldVerification:
    """Runs deterministic Rust FII cash-DRE reconciliation and yield verification."""
    effective_price, price_source = _resolve_effective_price(report, reference_share_price_brl)

    shares_outstanding = _metric_decimal(report.shares_outstanding)
    if shares_outstanding <= Decimal("0"):
        msg = "Extracted report is missing a positive shares_outstanding figure."
        raise ValueError(msg)

    headline_ps = _metric_decimal(report.headline_distribution_per_share_brl)
    if headline_ps < Decimal("0"):
        msg = "Extracted headline_distribution_per_share_brl must be non-negative."
        raise ValueError(msg)

    rust_input = engine.PyFiiDreVerificationInput(
        shares_outstanding=shares_outstanding,
        recurring_revenues_brl=_metric_decimal(report.recurring_revenues_brl),
        recurring_expenses_brl=abs(_metric_decimal(report.recurring_expenses_brl)),
        non_recurring_net_result_brl=_non_recurring_net_after_performance_fee(report),
        reserve_movement_brl=_metric_decimal(report.reserve_movement_brl),
        headline_distribution_per_share_brl=headline_ps,
        reported_total_net_result_brl=_optional_metric_decimal(
            report.reported_total_net_result_brl
        ),
        reported_total_net_result_per_share_brl=_optional_metric_decimal(
            report.reported_total_net_result_per_share_brl
        ),
        headline_distribution_total_brl=_optional_metric_decimal(
            report.headline_distribution_total_brl
        ),
        effective_share_price_brl=effective_price,
        nav_per_share_brl=_optional_metric_decimal(report.nav_per_share_brl),
        reported_monthly_headline_yield_pct=_optional_metric_decimal(
            report.reported_monthly_headline_yield_pct
        ),
        reported_annualized_headline_yield_pct=_optional_metric_decimal(
            report.reported_annualized_headline_yield_pct
        ),
        reported_monthly_recurring_yield_pct=_optional_metric_decimal(
            report.reported_monthly_recurring_yield_pct
        ),
        reported_annualized_recurring_yield_pct=_optional_metric_decimal(
            report.reported_annualized_recurring_yield_pct
        ),
    )

    res = engine.verify_fii_recurring_yield(rust_input)
    return FIIYieldVerification(
        price_source=price_source,
        effective_share_price_brl=effective_price,
        recurring_result_brl=res.recurring_result_brl,
        computed_total_net_result_brl=res.computed_total_net_result_brl,
        recurring_result_per_share_brl=res.recurring_result_per_share_brl,
        non_recurring_result_per_share_brl=res.non_recurring_result_per_share_brl,
        reserve_movement_per_share_brl=res.reserve_movement_per_share_brl,
        computed_total_net_result_per_share_brl=res.computed_total_net_result_per_share_brl,
        implied_distribution_per_share_brl=res.implied_distribution_per_share_brl,
        net_result_per_share_delta_brl=res.net_result_per_share_delta_brl,
        distribution_per_share_delta_brl=res.distribution_per_share_delta_brl,
        distribution_coverage_ratio=res.distribution_coverage_ratio,
        p_vp_ratio=res.p_vp_ratio,
        monthly_recurring_yield_pct=res.monthly_recurring_yield_pct,
        simple_annualized_recurring_yield_pct=res.simple_annualized_recurring_yield_pct,
        compound_annualized_recurring_yield_pct=res.compound_annualized_recurring_yield_pct,
        monthly_headline_yield_pct=res.monthly_headline_yield_pct,
        simple_annualized_headline_yield_pct=res.simple_annualized_headline_yield_pct,
        compound_annualized_headline_yield_pct=res.compound_annualized_headline_yield_pct,
        non_recurring_yield_spread_pct=res.non_recurring_yield_spread_pct,
        dre_arithmetic_status=res.dre_arithmetic_status,
        yield_verification_status=res.yield_verification_status,
        annualized_recurring_match=res.annualized_recurring_match,
        annualized_headline_match=res.annualized_headline_match,
        calculation_hash=res.calculation_hash,
    )


class FIIAuditService:
    """Coordinates Private Document storage, extraction caching, LLM grounding, and Rust verification."""

    def __init__(
        self,
        *,
        settings: SalomonSettings,
        repository: FIIAuditRepository,
        document_store: DocumentStore,
        extractor: FIIAuditExtractor | None = None,
        credential_provider: CredentialProvider | None = None,
        extractor_factory: ExtractorFactory | None = None,
        parser_registry: DocumentParserRegistry | None = None,
    ) -> None:
        self._settings = settings
        self._repository = repository
        self._document_store = document_store
        self._extractor = extractor
        self._credential_provider = credential_provider
        self._extractor_factory = extractor_factory
        self._parser_registry = parser_registry or create_default_registry()

    async def audit_pdf(
        self,
        *,
        workspace_id: str,
        pdf_bytes: bytes,
        file_name: str,
        reference_share_price_brl: Decimal | None = None,
        parser_name: str | None = None,
        force_reextract: bool = False,
    ) -> FIIMonthlyAuditRecord:
        if not pdf_bytes or not pdf_bytes.lstrip().startswith(b"%PDF-"):
            msg = "Uploaded file is not a valid PDF document (%PDF- header missing)."
            raise InvalidPDFUploadError(msg)
        if len(pdf_bytes) > self._settings.max_upload_bytes:
            msg = f"PDF exceeds maximum allowed size ({self._settings.max_upload_bytes} bytes)."
            raise InvalidPDFUploadError(msg)

        if reference_share_price_brl is not None and reference_share_price_brl <= Decimal("0"):
            msg = "reference_share_price_brl must be strictly positive."
            raise InvalidPDFUploadError(msg)

        document_sha256 = hashlib.sha256(pdf_bytes).hexdigest()
        stored = (
            None
            if force_reextract
            else await self._repository.get_cached_extraction(workspace_id, document_sha256)
        )
        cache_hit = stored is not None

        if stored is None:
            extractor = await self._resolve_extractor(workspace_id)

            selected_parser_name = parser_name or self._settings.document_parser
            parser = self._parser_registry.resolve(selected_parser_name)
            parsed_doc = parser.parse_pdf(pdf_bytes, file_name=file_name)

            s3_key = f"workspaces/{workspace_id}/docs/{document_sha256}.pdf"
            await self._document_store.put_bytes(s3_key, pdf_bytes, content_type="application/pdf")

            outcome = await extractor.extract_fii_report(
                pdf_bytes=pdf_bytes,
                file_name=file_name,
                document_sha256=document_sha256,
                parsed_document=parsed_doc,
            )
            await self._repository.record_agent_run_audit(
                workspace_id=workspace_id,
                workflow_name="fii_relatorio_gerencial_audit",
                usage=outcome.usage,
            )
            stored = await self._repository.save_private_document_and_extraction(
                workspace_id=workspace_id,
                document_sha256=document_sha256,
                file_name=file_name,
                s3_key=s3_key,
                size_bytes=len(pdf_bytes),
                page_count=parsed_doc.page_count,
                parser_name=parser.parser_name,
                report=outcome.report,
            )

        verification = verify_report_with_rust(
            stored.report,
            reference_share_price_brl=reference_share_price_brl,
        )
        record = FIIMonthlyAuditRecord(
            audit_id=str(uuid.uuid4()),
            workspace_id=workspace_id,
            extraction_id=stored.extraction_id,
            document_sha256=stored.document_sha256,
            file_name=stored.file_name,
            page_count=stored.page_count,
            parser_name=stored.parser_name,
            extraction_cache_hit=cache_hit,
            extracted_report=stored.report,
            verification=verification,
            created_at=datetime.now(UTC),
        )
        return await self._repository.save_audit(record)

    async def _resolve_extractor(self, workspace_id: str) -> FIIAuditExtractor:
        if self._extractor is not None:
            return self._extractor
        if self._credential_provider is None or self._extractor_factory is None:
            msg = (
                "Anthropic FII extractor is not configured. "
                "Set ANTHROPIC_API_KEY (or SALOMON_ANTHROPIC_API_KEY) to extract uncached PDFs."
            )
            raise ExtractionNotConfiguredError(msg)
        decision = await self._credential_provider.resolve_inference_access(
            workspace_id, estimated_cost_usd=_ESTIMATED_EXTRACTION_COST_USD
        )
        if not decision.allowed or decision.api_key is None:
            raise ExtractionNotConfiguredError(
                decision.reason or "Inference is not permitted for this Workspace."
            )
        return self._extractor_factory(decision.api_key)

    async def recalculate_audit(
        self,
        *,
        workspace_id: str,
        audit_id: str,
        reference_share_price_brl: Decimal | None,
    ) -> FIIMonthlyAuditRecord:
        existing = await self._repository.get_audit(workspace_id, audit_id)
        if existing is None:
            msg = f"FII audit '{audit_id}' not found in active Workspace."
            raise AuditNotFoundError(msg)

        verification = verify_report_with_rust(
            existing.extracted_report,
            reference_share_price_brl=reference_share_price_brl,
        )
        updated = existing.model_copy(update={"verification": verification})
        return await self._repository.save_audit(updated)

    async def get_audit(self, *, workspace_id: str, audit_id: str) -> FIIMonthlyAuditRecord:
        existing = await self._repository.get_audit(workspace_id, audit_id)
        if existing is None:
            msg = f"FII audit '{audit_id}' not found in active Workspace."
            raise AuditNotFoundError(msg)
        return existing

    async def list_audits(
        self, *, workspace_id: str, limit: int = 50
    ) -> list[FIIMonthlyAuditSummary]:
        return await self._repository.list_audits(workspace_id, limit=limit)

    async def get_private_document_bytes(
        self, *, workspace_id: str, document_sha256: str
    ) -> tuple[PrivateDocumentMeta, bytes]:
        meta = await self._repository.get_private_document(workspace_id, document_sha256)
        if meta is None:
            msg = f"Private Document '{document_sha256}' not found in active Workspace."
            raise AuditNotFoundError(msg)
        try:
            content = await self._document_store.get_bytes(meta.s3_key)
        except FileNotFoundError as exc:
            msg = f"Private Document object '{document_sha256}' missing from store."
            raise AuditNotFoundError(msg) from exc
        return (meta, content)
