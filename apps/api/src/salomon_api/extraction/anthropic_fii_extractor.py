"""Two-phase Anthropic API v2026-10-21 grounded FII report extractor."""

from __future__ import annotations

import json
import logging
from decimal import Decimal, InvalidOperation
from typing import Any, Literal

import anthropic
from anthropic.types import Message
from pydantic import BaseModel, Field

from salomon_api.extraction.pii import scrub_pii
from salomon_api.extraction.prompts import PHASE1_SYSTEM_PROMPT, PHASE2_SYSTEM_PROMPT
from salomon_core.domain import CitationAnchor, GroundedMetric
from salomon_core.fii import (
    ExtractionUsageTelemetry,
    FIIExtractedReport,
    FIIReferenceMonth,
    FIISegment,
    FIITicker,
)
from salomon_core.ports import FIIExtractionOutcome, ParsedDocument
from salomon_core.settings import ModelPricing
from salomon_parsing.bbox_matcher import match_citation_bbox

logger = logging.getLogger("salomon.extraction.fii")

_ONE_MILLION = Decimal("1000000")


class _Phase2MetricWire(BaseModel):
    value: str | None = None
    unit: str
    currency: Literal["BRL", "USD"] | None = None
    period: str
    status: Literal["verified", "not_found", "ambiguous"]
    evidence_ids: list[str] = Field(default_factory=list)


class _Phase2FIIWire(BaseModel):
    ticker: FIITicker
    fund_name: str = Field(min_length=1)
    segment: FIISegment
    reference_month: FIIReferenceMonth
    shares_outstanding: _Phase2MetricWire
    recurring_revenues_brl: _Phase2MetricWire
    recurring_expenses_brl: _Phase2MetricWire
    non_recurring_net_result_brl: _Phase2MetricWire
    performance_fee_brl: _Phase2MetricWire
    reserve_movement_brl: _Phase2MetricWire
    reported_total_net_result_brl: _Phase2MetricWire
    reported_total_net_result_per_share_brl: _Phase2MetricWire
    headline_distribution_total_brl: _Phase2MetricWire
    headline_distribution_per_share_brl: _Phase2MetricWire
    closing_share_price_brl: _Phase2MetricWire
    nav_per_share_brl: _Phase2MetricWire
    reported_monthly_headline_yield_pct: _Phase2MetricWire
    reported_annualized_headline_yield_pct: _Phase2MetricWire
    reported_monthly_recurring_yield_pct: _Phase2MetricWire
    reported_annualized_recurring_yield_pct: _Phase2MetricWire
    physical_vacancy_pct: _Phase2MetricWire
    financial_vacancy_pct: _Phase2MetricWire
    line_item_notes: list[str] = Field(default_factory=list)


def _enforce_strict_json_schema(node: Any) -> Any:
    """Recursively sets `additionalProperties: false` and full `required` for strict JSON Schema."""
    if isinstance(node, dict):
        updated: dict[str, Any] = {k: _enforce_strict_json_schema(v) for k, v in node.items()}
        if updated.get("type") == "object":
            updated["additionalProperties"] = False
            properties = updated.get("properties")
            if isinstance(properties, dict):
                updated["required"] = list(properties.keys())
        return updated
    if isinstance(node, list):
        return [_enforce_strict_json_schema(item) for item in node]
    return node


def _render_parsed_tables(parsed_document: ParsedDocument) -> str:
    if not parsed_document.tables:
        return "No structured tables pre-extracted by local DocumentParser."

    chunks: list[str] = []
    for index, table in enumerate(parsed_document.tables[:20], start=1):
        lines = [f"### Table {index} (Page {table.page_number})"]
        for row in table.rows[:40]:
            cleaned = [cell.replace("\n", " ").strip() for cell in row]
            lines.append(" | ".join(cleaned))
        chunks.append("\n".join(lines))
    return "\n\n".join(chunks)


def _extract_citation_catalog(message: Message) -> tuple[str, list[dict[str, Any]]]:
    narrative_parts: list[str] = []
    evidence: list[dict[str, Any]] = []
    seen: set[tuple[int, str]] = set()

    for block in message.content:
        if getattr(block, "type", None) != "text":
            continue
        text = str(getattr(block, "text", ""))
        if text:
            narrative_parts.append(text)
        for citation in getattr(block, "citations", None) or []:
            cited_text = str(getattr(citation, "cited_text", "")).strip()
            page_no = int(getattr(citation, "start_page_number", 1) or 1)
            if not cited_text or (page_no, cited_text) in seen:
                continue
            seen.add((page_no, cited_text))
            evidence.append(
                {
                    "evidence_id": f"ev_{len(evidence) + 1}",
                    "page_number": max(page_no, 1),
                    "cited_text": cited_text,
                }
            )

    return ("\n".join(narrative_parts).strip(), evidence)


def _parse_decimal_str(raw: str | None) -> Decimal | None:
    if raw is None:
        return None
    cleaned = raw.strip().replace("R$", "").replace("%", "").replace(" ", "")
    if not cleaned:
        return None
    # Normalize Brazilian comma decimals when unambiguously formatted (e.g. "1.250,00" or "4,50").
    if "," in cleaned and "." in cleaned:
        cleaned = cleaned.replace(".", "").replace(",", ".")
    elif "," in cleaned:
        cleaned = cleaned.replace(",", ".")
    try:
        return Decimal(cleaned)
    except InvalidOperation:
        return None


def _rehydrate_metric(
    *,
    metric_name: str,
    wire: _Phase2MetricWire,
    evidence_by_id: dict[str, dict[str, Any]],
    parsed_document: ParsedDocument,
    document_sha256: str,
    file_name: str,
) -> GroundedMetric:
    anchors: list[CitationAnchor] = []
    for ev_id in wire.evidence_ids:
        entry = evidence_by_id.get(ev_id)
        if entry is None:
            continue
        page_number = int(entry["page_number"])
        cited_text = str(entry["cited_text"])
        bbox, precision = match_citation_bbox(
            parsed_document, page_number=page_number, cited_text=cited_text
        )
        anchors.append(
            CitationAnchor(
                document_sha256=document_sha256,
                visibility="workspace_private",
                file_name=file_name,
                page_number=page_number,
                cited_text=cited_text,
                bbox_coords=bbox,
                bbox_precision=precision,
            )
        )

    parsed_value = _parse_decimal_str(wire.value)
    status = wire.status

    if status == "not_found" or parsed_value is None:
        return GroundedMetric(
            metric_name=metric_name,
            value=None,
            unit=wire.unit,
            currency=wire.currency,
            period=wire.period,
            status="not_found" if wire.status == "not_found" else "ambiguous",
            citations=anchors,
        )

    # Anti-hallucination guardrail (Failure Taxonomy Class 3): never emit 'verified' without anchors.
    if status == "verified" and not anchors:
        status = "ambiguous"

    return GroundedMetric(
        metric_name=metric_name,
        value=parsed_value,
        unit=wire.unit,
        currency=wire.currency,
        period=wire.period,
        status=status,
        citations=anchors,
    )


def _compute_usage_cost(
    *,
    model_id: str,
    pricing: ModelPricing,
    input_tokens: int,
    output_tokens: int,
    cache_write_tokens: int,
    cache_read_tokens: int,
) -> ExtractionUsageTelemetry:
    cost = (
        (Decimal(input_tokens) * pricing.input_usd_per_mtok)
        + (Decimal(output_tokens) * pricing.output_usd_per_mtok)
        + (Decimal(cache_write_tokens) * pricing.cache_write_usd_per_mtok)
        + (Decimal(cache_read_tokens) * pricing.cache_read_usd_per_mtok)
    ) / _ONE_MILLION

    return ExtractionUsageTelemetry(
        model_id=model_id,
        input_tokens=input_tokens,
        output_tokens=output_tokens,
        cache_write_tokens=cache_write_tokens,
        cache_read_tokens=cache_read_tokens,
        estimated_cost_usd=cost.quantize(Decimal("0.000001")),
    )


class AnthropicFIIAuditExtractor:
    """Executes Phase 1 Citations extraction and Phase 2 strict JSON compilation."""

    def __init__(
        self,
        *,
        model_id: str,
        pricing: ModelPricing | None = None,
        api_key: str | None = None,
        max_retries: int = 4,
        client: anthropic.AsyncAnthropic | None = None,
    ) -> None:
        """`model_id` and `pricing` come from `SalomonSettings` (never hardcoded here).

        Transient `429`/`529`/5xx responses are retried with exponential backoff by the Anthropic
        SDK client (`max_retries`). This single-shot grounded extraction (ADR-0003) is not an agent
        loop, so it uses the Messages/Files/Citations APIs directly rather than `claude-agent-sdk`.
        """
        if client is not None:
            self._client = client
        elif api_key:
            self._client = anthropic.AsyncAnthropic(api_key=api_key, max_retries=max_retries)
        else:
            msg = "ANTHROPIC_API_KEY is required for live FII PDF extraction."
            raise RuntimeError(msg)
        self._model_id = model_id
        self._pricing = pricing or ModelPricing()

    async def extract_fii_report(
        self,
        *,
        pdf_bytes: bytes,
        file_name: str,
        document_sha256: str,
        parsed_document: ParsedDocument,
    ) -> FIIExtractionOutcome:
        safe_file_name = scrub_pii(file_name)
        tables_summary = scrub_pii(_render_parsed_tables(parsed_document))

        uploaded = await self._client.files.upload(
            file=(safe_file_name, pdf_bytes, "application/pdf")
        )
        try:
            phase1_response = await self._client.messages.create(
                model=self._model_id,
                max_tokens=4096,
                system=[
                    {
                        "type": "text",
                        "text": PHASE1_SYSTEM_PROMPT,
                        "cache_control": {"type": "ephemeral"},
                    }
                ],
                messages=[
                    {
                        "role": "user",
                        "content": [
                            {
                                "type": "document",
                                "source": {"type": "file", "file_id": uploaded.id},
                                "title": safe_file_name,
                                "citations": {"enabled": True},
                                "cache_control": {"type": "ephemeral"},
                            },
                            {
                                "type": "text",
                                "text": (
                                    "Extract and cite all monthly cash-DRE lines, share count, "
                                    "headline distribution, share price, NAV, vacancy, and reported "
                                    "yields.\n\nPre-parsed tables for numerical precision:\n"
                                    f"{tables_summary}"
                                ),
                            },
                        ],
                    }
                ],
            )
        finally:
            try:
                await self._client.files.delete(uploaded.id)
            except Exception as exc:
                logger.warning("Failed to delete temporary Anthropic file %s: %s", uploaded.id, exc)

        if not isinstance(phase1_response, Message):
            msg = "Unexpected streaming response during Phase 1 FII extraction."
            raise TypeError(msg)

        phase1_text, evidence_catalog = _extract_citation_catalog(phase1_response)
        evidence_by_id = {item["evidence_id"]: item for item in evidence_catalog}

        strict_schema = _enforce_strict_json_schema(_Phase2FIIWire.model_json_schema())
        phase2_payload = json.dumps(
            {
                "phase1_findings": phase1_text,
                "evidence_catalog": evidence_catalog,
            },
            ensure_ascii=False,
        )

        phase2_response = await self._client.messages.create(
            model=self._model_id,
            max_tokens=4096,
            system=[
                {
                    "type": "text",
                    "text": PHASE2_SYSTEM_PROMPT,
                    "cache_control": {"type": "ephemeral"},
                }
            ],
            output_config={
                "format": {
                    "type": "json_schema",
                    "schema": strict_schema,
                }
            },
            messages=[
                {
                    "role": "user",
                    "content": phase2_payload,
                }
            ],
        )
        if not isinstance(phase2_response, Message):
            msg = "Unexpected streaming response during Phase 2 FII compilation."
            raise TypeError(msg)

        json_text = "".join(
            str(getattr(block, "text", ""))
            for block in phase2_response.content
            if getattr(block, "type", None) == "text"
        )
        wire_report = _Phase2FIIWire.model_validate_json(json_text)

        metric_fields = (
            "shares_outstanding",
            "recurring_revenues_brl",
            "recurring_expenses_brl",
            "non_recurring_net_result_brl",
            "performance_fee_brl",
            "reserve_movement_brl",
            "reported_total_net_result_brl",
            "reported_total_net_result_per_share_brl",
            "headline_distribution_total_brl",
            "headline_distribution_per_share_brl",
            "closing_share_price_brl",
            "nav_per_share_brl",
            "reported_monthly_headline_yield_pct",
            "reported_annualized_headline_yield_pct",
            "reported_monthly_recurring_yield_pct",
            "reported_annualized_recurring_yield_pct",
            "physical_vacancy_pct",
            "financial_vacancy_pct",
        )
        rehydrated: dict[str, GroundedMetric] = {}
        for field_name in metric_fields:
            wire_metric: _Phase2MetricWire = getattr(wire_report, field_name)
            rehydrated[field_name] = _rehydrate_metric(
                metric_name=field_name,
                wire=wire_metric,
                evidence_by_id=evidence_by_id,
                parsed_document=parsed_document,
                document_sha256=document_sha256,
                file_name=file_name,
            )

        report = FIIExtractedReport(
            ticker=wire_report.ticker,
            fund_name=wire_report.fund_name,
            segment=wire_report.segment,
            reference_month=wire_report.reference_month,
            line_item_notes=wire_report.line_item_notes,
            **rehydrated,
        )

        p1_usage = phase1_response.usage
        p2_usage = phase2_response.usage
        usage = _compute_usage_cost(
            model_id=self._model_id,
            pricing=self._pricing,
            input_tokens=int(p1_usage.input_tokens) + int(p2_usage.input_tokens),
            output_tokens=int(p1_usage.output_tokens) + int(p2_usage.output_tokens),
            cache_write_tokens=int(getattr(p1_usage, "cache_creation_input_tokens", 0) or 0)
            + int(getattr(p2_usage, "cache_creation_input_tokens", 0) or 0),
            cache_read_tokens=int(getattr(p1_usage, "cache_read_input_tokens", 0) or 0)
            + int(getattr(p2_usage, "cache_read_input_tokens", 0) or 0),
        )

        return FIIExtractionOutcome(report=report, usage=usage)
