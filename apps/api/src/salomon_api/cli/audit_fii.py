"""CLI runner to audit a local FII Relatório Gerencial PDF end-to-end."""

from __future__ import annotations

import argparse
import asyncio
import sys
from collections.abc import Sequence
from decimal import Decimal
from pathlib import Path

from rich.console import Console
from rich.table import Table

from salomon_api.extraction.anthropic_fii_extractor import AnthropicFIIAuditExtractor
from salomon_api.services.fii_audit_service import FIIAuditService
from salomon_api.storage.in_memory_fii_repo import (
    InMemoryDocumentStore,
    InMemoryFIIAuditRepository,
)
from salomon_core.fii import FIIMonthlyAuditRecord
from salomon_core.settings import SalomonSettings


async def _run_audit(
    *,
    pdf_path: Path,
    price_override: Decimal | None,
    parser_name: str | None,
) -> FIIMonthlyAuditRecord:
    settings = SalomonSettings()
    if (
        settings.anthropic_api_key is None
        or not settings.anthropic_api_key.get_secret_value().strip()
    ):
        msg = "ANTHROPIC_API_KEY (or SALOMON_ANTHROPIC_API_KEY) must be configured in environment or .env."
        raise RuntimeError(msg)

    extractor = AnthropicFIIAuditExtractor(
        api_key=settings.anthropic_api_key.get_secret_value().strip(),
        model_id=settings.anthropic_model_extraction,
        pricing=settings.anthropic_extraction_pricing,
        max_retries=settings.anthropic_max_retries,
    )
    service = FIIAuditService(
        settings=settings,
        repository=InMemoryFIIAuditRepository(),
        document_store=InMemoryDocumentStore(),
        extractor=extractor,
    )
    return await service.audit_pdf(
        workspace_id=settings.default_workspace_id,
        pdf_bytes=pdf_path.read_bytes(),
        file_name=pdf_path.name,
        reference_share_price_brl=price_override,
        parser_name=parser_name,
    )


def _render_rich_summary(record: FIIMonthlyAuditRecord, console: Console) -> None:
    report = record.extracted_report
    verif = record.verification

    table = Table(title=f"FII Monthly Audit — {report.ticker} ({report.reference_month})")
    table.add_column("Metric", style="bold")
    table.add_column("Value")

    table.add_row("Fund", f"{report.fund_name} ({report.segment})")
    table.add_row("Parser / Pages", f"{record.parser_name} / {record.page_count} pages")
    table.add_row("DRE Arithmetic", verif.dre_arithmetic_status)
    table.add_row("Verification Verdict", verif.yield_verification_status)
    table.add_row("Recurring Result / Share", f"R$ {verif.recurring_result_per_share_brl}")
    table.add_row(
        "Headline Distribution / Share", f"R$ {report.headline_distribution_per_share_brl.value}"
    )
    table.add_row(
        "Distribution Coverage",
        str(verif.distribution_coverage_ratio)
        if verif.distribution_coverage_ratio is not None
        else "N/A (0 distribution)",
    )
    table.add_row(
        "Effective Share Price", f"R$ {verif.effective_share_price_brl} ({verif.price_source})"
    )
    table.add_row("Monthly Recurring Yield", f"{verif.monthly_recurring_yield_pct}%")
    table.add_row("12x Simple Recurring Yield", f"{verif.simple_annualized_recurring_yield_pct}%")
    table.add_row("Compound Recurring Yield", f"{verif.compound_annualized_recurring_yield_pct}%")
    table.add_row("Monthly Headline Yield", f"{verif.monthly_headline_yield_pct}%")
    table.add_row("Calculation Hash", verif.calculation_hash)

    console.print(table)


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="audit-fii")
    parser.add_argument("pdf_path", type=Path, help="Path to a FII Relatório Gerencial PDF.")
    parser.add_argument(
        "--price",
        type=Decimal,
        default=None,
        help="Optional override share price in BRL (e.g., 152.50).",
    )
    parser.add_argument(
        "--parser",
        choices=("pdfplumber", "docling", "auto"),
        default=None,
        help="DocumentParser adapter to use (default: SALOMON_DOCUMENT_PARSER, i.e. auto).",
    )
    parser.add_argument("--json", action="store_true", help="Print full JSON audit payload.")
    args = parser.parse_args(argv)

    if not args.pdf_path.is_file():
        sys.stderr.write(f"PDF not found: {args.pdf_path}\n")
        return 2

    try:
        record = asyncio.run(
            _run_audit(
                pdf_path=args.pdf_path,
                price_override=args.price,
                parser_name=args.parser,
            )
        )
    except RuntimeError as exc:
        sys.stderr.write(f"Error: {exc}\n")
        return 1

    if args.json:
        sys.stdout.write(f"{record.model_dump_json(indent=2)}\n")
    else:
        _render_rich_summary(record, Console())
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
