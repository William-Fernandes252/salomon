"""Unit tests for the 2-phase Anthropic API v2026-10-21 grounded FII extractor."""

from __future__ import annotations

import json
from decimal import Decimal
from types import SimpleNamespace
from typing import Any

import pytest
from anthropic.types import Message

from salomon_api.extraction.anthropic_fii_extractor import (
    AnthropicFIIAuditExtractor,
    _enforce_strict_json_schema,
)
from salomon_core.ports import ParsedBlock, ParsedDocument


class _FakeFilesAPI:
    def __init__(self) -> None:
        self.uploaded_calls: list[Any] = []
        self.deleted_ids: list[str] = []

    async def upload(self, *, file: Any) -> SimpleNamespace:
        self.uploaded_calls.append(file)
        return SimpleNamespace(id="file_test_123")

    async def delete(self, file_id: str) -> SimpleNamespace:
        self.deleted_ids.append(file_id)
        return SimpleNamespace(id=file_id, deleted=True)


class _FakeMessagesAPI:
    def __init__(self, phase2_payload: dict[str, Any], *, fail_phase1: bool = False) -> None:
        self.calls: list[dict[str, Any]] = []
        self._phase2_payload = phase2_payload
        self._fail_phase1 = fail_phase1

    async def create(self, **kwargs: Any) -> Message:
        self.calls.append(kwargs)
        if len(self.calls) == 1:
            if self._fail_phase1:
                raise RuntimeError("Simulated Phase 1 API error")
            return Message.model_validate(
                {
                    "id": "msg_phase1",
                    "type": "message",
                    "role": "assistant",
                    "model": kwargs["model"],
                    "stop_reason": "end_turn",
                    "stop_sequence": None,
                    "usage": {
                        "input_tokens": 1000,
                        "output_tokens": 200,
                        "cache_creation_input_tokens": 500,
                        "cache_read_input_tokens": 0,
                    },
                    "content": [
                        {
                            "type": "text",
                            "text": "Receita de locacao foi R$ 1.250.000,00.",
                            "citations": [
                                {
                                    "type": "page_location",
                                    "cited_text": "Receita de Locacao: R$ 1.250.000,00",
                                    "document_index": 0,
                                    "document_title": "hglg11.pdf",
                                    "start_page_number": 3,
                                    "end_page_number": 3,
                                },
                                {
                                    "type": "page_location",
                                    "cited_text": "Cota fechamento: R$ 158,00",
                                    "document_index": 0,
                                    "document_title": "hglg11.pdf",
                                    "start_page_number": 1,
                                    "end_page_number": 1,
                                },
                            ],
                        }
                    ],
                }
            )

        return Message.model_validate(
            {
                "id": "msg_phase2",
                "type": "message",
                "role": "assistant",
                "model": kwargs["model"],
                "stop_reason": "end_turn",
                "stop_sequence": None,
                "usage": {
                    "input_tokens": 500,
                    "output_tokens": 300,
                    "cache_creation_input_tokens": 0,
                    "cache_read_input_tokens": 400,
                },
                "content": [
                    {
                        "type": "text",
                        "text": json.dumps(self._phase2_payload),
                    }
                ],
            }
        )


def _wire_metric(
    value: str | None,
    unit: str,
    status: str = "verified",
    evidence_ids: list[str] | None = None,
) -> dict[str, Any]:
    return {
        "value": value,
        "unit": unit,
        "currency": "BRL" if unit == "BRL" else None,
        "period": "2026-10",
        "status": status,
        "evidence_ids": evidence_ids or [],
    }


def _sample_phase2_payload(*, missing_citation_on_verified: bool = False) -> dict[str, Any]:
    return {
        "ticker": "HGLG11",
        "fund_name": "CSHG Logistica FII",
        "segment": "tijolo",
        "reference_month": "2026-10",
        "shares_outstanding": _wire_metric("1000000", "shares", "verified", ["ev_1"]),
        "recurring_revenues_brl": _wire_metric("1250000.00", "BRL", "verified", ["ev_1"]),
        "recurring_expenses_brl": _wire_metric(
            "150000.00",
            "BRL",
            "verified",
            [] if missing_citation_on_verified else ["ev_1"],
        ),
        "non_recurring_net_result_brl": _wire_metric("0.00", "BRL", "verified", ["ev_1"]),
        "performance_fee_brl": _wire_metric("0.00", "BRL", "not_found"),
        "reserve_movement_brl": _wire_metric("-50000.00", "BRL", "verified", ["ev_1"]),
        "reported_total_net_result_brl": _wire_metric("1100000.00", "BRL", "verified", ["ev_1"]),
        "reported_total_net_result_per_share_brl": _wire_metric(
            "1.10", "BRL", "verified", ["ev_1"]
        ),
        "headline_distribution_total_brl": _wire_metric("1050000.00", "BRL", "verified", ["ev_1"]),
        "headline_distribution_per_share_brl": _wire_metric("1.05", "BRL", "verified", ["ev_1"]),
        "closing_share_price_brl": _wire_metric("158.00", "BRL", "verified", ["ev_2"]),
        "nav_per_share_brl": _wire_metric("160.00", "BRL", "verified", ["ev_2"]),
        "reported_monthly_headline_yield_pct": _wire_metric(None, "pct", "not_found"),
        "reported_annualized_headline_yield_pct": _wire_metric(None, "pct", "not_found"),
        "reported_monthly_recurring_yield_pct": _wire_metric(None, "pct", "not_found"),
        "reported_annualized_recurring_yield_pct": _wire_metric(None, "pct", "not_found"),
        "physical_vacancy_pct": _wire_metric("4.5", "pct", "verified", ["ev_1"]),
        "financial_vacancy_pct": _wire_metric(None, "pct", "not_found"),
        "line_item_notes": ["Standard tijolo monthly DRE"],
    }


async def test_two_phase_extractor_follows_api_2026_10_21_and_reconciles_bboxes() -> None:
    files_api = _FakeFilesAPI()
    messages_api = _FakeMessagesAPI(_sample_phase2_payload(missing_citation_on_verified=True))
    fake_client: Any = SimpleNamespace(files=files_api, messages=messages_api)

    extractor = AnthropicFIIAuditExtractor(client=fake_client, model_id="claude-sonnet-5-5")
    parsed_doc = ParsedDocument(
        parser_name="pdfplumber",
        file_name="hglg11.pdf",
        page_count=3,
        blocks=(
            ParsedBlock(
                page_number=3,
                text="Receita de Locacao: R$ 1.250.000,00",
                bbox=(0.1, 0.3, 0.6, 0.35),
            ),
        ),
        tables=(),
    )

    outcome = await extractor.extract_fii_report(
        pdf_bytes=b"%PDF-1.4 sample",
        file_name="hglg11.pdf",
        document_sha256="a" * 64,
        parsed_document=parsed_doc,
    )

    assert len(messages_api.calls) == 2
    p1_call, p2_call = messages_api.calls

    # API v2026-10-21 guardrails: zero removed sampling params and strict 2-phase separation.
    for call in (p1_call, p2_call):
        for forbidden in ("temperature", "top_p", "top_k"):
            assert forbidden not in call

    assert "output_config" not in p1_call
    assert p1_call["messages"][0]["content"][0]["citations"] == {"enabled": True}
    assert "output_config" in p2_call
    assert isinstance(p2_call["messages"][0]["content"], str)

    # Uploaded temporary file must be cleaned up.
    assert files_api.deleted_ids == ["file_test_123"]

    # Matched block on page 3 gets exact_block; unmatched KPI banner on page 1 falls back cleanly.
    rev_anchor = outcome.report.recurring_revenues_brl.citations[0]
    assert rev_anchor.bbox_precision == "exact_block"
    assert rev_anchor.bbox_coords == (0.1, 0.3, 0.6, 0.35)
    assert rev_anchor.visibility == "workspace_private"

    price_anchor = outcome.report.closing_share_price_brl.citations[0]
    assert price_anchor.bbox_precision == "page_fallback"
    assert price_anchor.bbox_coords == (0.0, 0.0, 1.0, 1.0)

    # Metric marked verified without any resolved citation anchor is downgraded to ambiguous.
    assert outcome.report.recurring_expenses_brl.status == "ambiguous"
    assert outcome.report.recurring_expenses_brl.value == Decimal("150000.00")

    # Token telemetry aggregated across both phases.
    assert outcome.usage.input_tokens == 1500
    assert outcome.usage.output_tokens == 500
    assert outcome.usage.cache_write_tokens == 500
    assert outcome.usage.cache_read_tokens == 400
    assert outcome.usage.estimated_cost_usd > Decimal("0")


async def test_two_phase_extractor_deletes_uploaded_file_even_on_phase1_failure() -> None:
    files_api = _FakeFilesAPI()
    messages_api = _FakeMessagesAPI(_sample_phase2_payload(), fail_phase1=True)
    fake_client: Any = SimpleNamespace(files=files_api, messages=messages_api)
    extractor = AnthropicFIIAuditExtractor(client=fake_client, model_id="claude-sonnet-5-5")

    parsed_doc = ParsedDocument(
        parser_name="pdfplumber",
        file_name="hglg11.pdf",
        page_count=1,
        blocks=(),
        tables=(),
    )

    with pytest.raises(RuntimeError, match="Simulated Phase 1 API error"):
        await extractor.extract_fii_report(
            pdf_bytes=b"%PDF-1.4 sample",
            file_name="hglg11.pdf",
            document_sha256="b" * 64,
            parsed_document=parsed_doc,
        )

    assert files_api.deleted_ids == ["file_test_123"]


def test_enforce_strict_json_schema_sets_additional_properties_and_required() -> None:
    raw = {
        "type": "object",
        "properties": {
            "a": {"type": "string"},
            "b": {"type": "integer"},
        },
        "$defs": {
            "Nested": {
                "type": "object",
                "properties": {"x": {"type": "string"}},
            }
        },
    }
    strict = _enforce_strict_json_schema(raw)
    assert strict["additionalProperties"] is False
    assert strict["required"] == ["a", "b"]
    assert strict["$defs"]["Nested"]["additionalProperties"] is False
    assert strict["$defs"]["Nested"]["required"] == ["x"]
