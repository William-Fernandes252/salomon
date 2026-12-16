"""Opt-in live integration test for running real FII PDFs against Anthropic API."""

from __future__ import annotations

import os
from pathlib import Path

import pytest

from salomon_api.extraction.anthropic_fii_extractor import AnthropicFIIAuditExtractor
from salomon_api.services.fii_audit_service import FIIAuditService
from salomon_api.storage.in_memory_fii_repo import (
    InMemoryDocumentStore,
    InMemoryFIIAuditRepository,
)
from salomon_core.settings import SalomonSettings


@pytest.mark.live
async def test_live_fii_pdf_extraction_and_verification() -> None:
    if os.environ.get("SALOMON_RUN_LIVE_TESTS") != "1":
        pytest.skip("Set SALOMON_RUN_LIVE_TESTS=1 and SALOMON_LIVE_FII_PDF to run live PDF test.")

    pdf_path_raw = os.environ.get("SALOMON_LIVE_FII_PDF", "").strip()
    if not pdf_path_raw:
        pytest.skip("Set SALOMON_LIVE_FII_PDF=/path/to/relatorio.pdf to run live PDF test.")

    settings = SalomonSettings()
    if (
        settings.anthropic_api_key is None
        or not settings.anthropic_api_key.get_secret_value().strip()
    ):
        pytest.fail("ANTHROPIC_API_KEY is required when SALOMON_RUN_LIVE_TESTS=1.")

    pdf_path = Path(pdf_path_raw)
    service = FIIAuditService(
        settings=settings,
        repository=InMemoryFIIAuditRepository(),
        document_store=InMemoryDocumentStore(),
        extractor=AnthropicFIIAuditExtractor(
            api_key=settings.anthropic_api_key.get_secret_value().strip(),
            model_id=settings.anthropic_model_extraction,
            pricing=settings.anthropic_extraction_pricing,
            max_retries=settings.anthropic_max_retries,
        ),
    )
    record = await service.audit_pdf(
        workspace_id=settings.default_workspace_id,
        pdf_bytes=pdf_path.read_bytes(),
        file_name=pdf_path.name,
        parser_name="pdfplumber",
    )
    assert record.extracted_report.ticker.endswith("11") or record.extracted_report.ticker.endswith(
        "11B"
    )
    assert len(record.verification.calculation_hash) == 64
