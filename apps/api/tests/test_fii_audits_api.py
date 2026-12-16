"""End-to-end API tests for FII audits, caching, Rust recalculation, and Workspace isolation."""

from __future__ import annotations

from decimal import Decimal

from fastapi.testclient import TestClient

from salomon_api.main import create_app
from salomon_api.storage.in_memory_fii_repo import (
    InMemoryDocumentStore,
    InMemoryFIIAuditRepository,
)
from salomon_core.domain import CitationAnchor, GroundedMetric
from salomon_core.fii import ExtractionUsageTelemetry, FIIExtractedReport
from salomon_core.ports import AuthenticatedMember, FIIExtractionOutcome, ParsedDocument
from salomon_core.settings import SalomonSettings


def _build_minimal_pdf(text_line: str) -> bytes:
    stream_body = f"BT\n/F1 12 Tf\n60 720 Td\n({text_line}) Tj\nET\n"
    objects = [
        "1 0 obj\n<< /Type /Catalog /Pages 2 0 R >>\nendobj\n",
        "2 0 obj\n<< /Type /Pages /Kids [3 0 R] /Count 1 >>\nendobj\n",
        (
            "3 0 obj\n"
            "<< /Type /Page /Parent 2 0 R /MediaBox [0 0 600 800] "
            "/Resources << /Font << /F1 4 0 R >> >> /Contents 5 0 R >>\n"
            "endobj\n"
        ),
        "4 0 obj\n<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>\nendobj\n",
        f"5 0 obj\n<< /Length {len(stream_body)} >>\nstream\n{stream_body}endstream\nendobj\n",
    ]
    header = b"%PDF-1.4\n"
    offsets: list[int] = []
    body = bytearray(header)
    for obj in objects:
        offsets.append(len(body))
        body.extend(obj.encode("latin-1"))

    xref_offset = len(body)
    body.extend(f"xref\n0 {len(objects) + 1}\n".encode("latin-1"))
    body.extend(b"0000000000 65535 f \n")
    for offset in offsets:
        body.extend(f"{offset:010d} 00000 n \n".encode("latin-1"))
    body.extend(
        (
            f"trailer\n<< /Size {len(objects) + 1} /Root 1 0 R >>\n"
            f"startxref\n{xref_offset}\n%%EOF\n"
        ).encode("latin-1")
    )
    return bytes(body)


class _StubFIIExtractor:
    def __init__(self) -> None:
        self.calls = 0

    async def extract_fii_report(
        self,
        *,
        pdf_bytes: bytes,
        file_name: str,
        document_sha256: str,
        parsed_document: ParsedDocument,
    ) -> FIIExtractionOutcome:
        _ = pdf_bytes
        self.calls += 1
        anchor = CitationAnchor(
            document_sha256=document_sha256,
            visibility="workspace_private",
            file_name=file_name,
            page_number=1,
            cited_text="HGLG11 Receita Locacao 1000000",
            bbox_coords=parsed_document.blocks[0].bbox
            if parsed_document.blocks
            else (0.0, 0.0, 1.0, 1.0),
            bbox_precision="exact_block" if parsed_document.blocks else "page_fallback",
        )

        def m(name: str, val: str | None, unit: str = "BRL") -> GroundedMetric:
            return GroundedMetric(
                metric_name=name,
                value=Decimal(val) if val is not None else None,
                unit=unit,
                currency="BRL" if unit == "BRL" else None,
                period="2026-10",
                status="not_found" if val is None else "verified",
                citations=[] if val is None else [anchor],
            )

        report = FIIExtractedReport(
            ticker="HGLG11",
            fund_name="CSHG Logistica FII",
            segment="tijolo",
            reference_month="2026-10",
            shares_outstanding=m("shares_outstanding", "1000000", "shares"),
            recurring_revenues_brl=m("recurring_revenues_brl", "1000000.00"),
            recurring_expenses_brl=m("recurring_expenses_brl", "120000.00"),
            non_recurring_net_result_brl=m("non_recurring_net_result_brl", "170000.00"),
            performance_fee_brl=m("performance_fee_brl", "0.00"),
            reserve_movement_brl=m("reserve_movement_brl", "50000.00"),
            reported_total_net_result_brl=m("reported_total_net_result_brl", "1050000.00"),
            reported_total_net_result_per_share_brl=m(
                "reported_total_net_result_per_share_brl", "1.05"
            ),
            headline_distribution_total_brl=m("headline_distribution_total_brl", "1100000.00"),
            headline_distribution_per_share_brl=m("headline_distribution_per_share_brl", "1.10"),
            closing_share_price_brl=m("closing_share_price_brl", "158.00"),
            nav_per_share_brl=m("nav_per_share_brl", "160.00"),
            reported_monthly_headline_yield_pct=m(
                "reported_monthly_headline_yield_pct", None, "pct"
            ),
            reported_annualized_headline_yield_pct=m(
                "reported_annualized_headline_yield_pct", None, "pct"
            ),
            reported_monthly_recurring_yield_pct=m(
                "reported_monthly_recurring_yield_pct", None, "pct"
            ),
            reported_annualized_recurring_yield_pct=m(
                "reported_annualized_recurring_yield_pct", None, "pct"
            ),
            physical_vacancy_pct=m("physical_vacancy_pct", "4.50", "pct"),
            financial_vacancy_pct=m("financial_vacancy_pct", "4.10", "pct"),
            line_item_notes=[],
        )
        usage = ExtractionUsageTelemetry(
            model_id="claude-sonnet-5-5",
            input_tokens=100,
            output_tokens=50,
            estimated_cost_usd=Decimal("0.000700"),
        )
        return FIIExtractionOutcome(report=report, usage=usage)


class _StaticWorkspaceAuth:
    def __init__(self, workspace_id: str) -> None:
        self._workspace_id = workspace_id

    async def authenticate(self, authorization_header: str | None) -> AuthenticatedMember:
        _ = authorization_header
        return AuthenticatedMember(
            member_id="member-1",
            workspace_id=self._workspace_id,
            role="owner",
        )


def test_fii_audit_upload_caching_recalculate_and_workspace_isolation() -> None:
    repo = InMemoryFIIAuditRepository()
    store = InMemoryDocumentStore()
    extractor = _StubFIIExtractor()
    settings = SalomonSettings(document_parser="pdfplumber")

    ws_a = "00000000-0000-0000-0000-000000000001"
    ws_b = "00000000-0000-0000-0000-000000000002"

    client_a = TestClient(
        create_app(
            settings,
            repository=repo,
            document_store=store,
            extractor=extractor,
            auth_provider=_StaticWorkspaceAuth(ws_a),
        )
    )
    client_b = TestClient(
        create_app(
            settings,
            repository=repo,
            document_store=store,
            extractor=extractor,
            auth_provider=_StaticWorkspaceAuth(ws_b),
        )
    )

    pdf_bytes = _build_minimal_pdf("HGLG11 Receita Locacao 1000000")

    # 1. First upload triggers extraction and Rust verification.
    res1 = client_a.post(
        "/api/v1/fii/audits",
        files={"file": ("hglg11.pdf", pdf_bytes, "application/pdf")},
        data={"parser": "pdfplumber"},
    )
    assert res1.status_code == 201
    body1 = res1.json()
    assert body1["extraction_cache_hit"] is False
    assert extractor.calls == 1
    assert body1["verification"]["yield_verification_status"] == "subsidized_distribution"
    assert Decimal(body1["verification"]["distribution_coverage_ratio"]) == Decimal("0.8000")
    audit_id = body1["audit_id"]
    sha256 = body1["document_sha256"]

    # 2. Second upload of identical PDF in same Workspace hits extraction cache ($0 LLM).
    res2 = client_a.post(
        "/api/v1/fii/audits",
        files={"file": ("hglg11.pdf", pdf_bytes, "application/pdf")},
    )
    assert res2.status_code == 201
    assert res2.json()["extraction_cache_hit"] is True
    assert extractor.calls == 1

    # 3. force_reextract bypasses extraction cache.
    res3 = client_a.post(
        "/api/v1/fii/audits",
        files={"file": ("hglg11.pdf", pdf_bytes, "application/pdf")},
        data={"force_reextract": "true"},
    )
    assert res3.status_code == 201
    assert res3.json()["extraction_cache_hit"] is False
    assert extractor.calls == 2

    # 4. Instant Rust-only recalculation with a new share price.
    recalc = client_a.post(
        f"/api/v1/fii/audits/{audit_id}/recalculate",
        json={"reference_share_price_brl": "140.00"},
    )
    assert recalc.status_code == 200
    recalc_body = recalc.json()
    assert recalc_body["verification"]["price_source"] == "member_override"
    assert Decimal(recalc_body["verification"]["effective_share_price_brl"]) == Decimal("140.00")
    assert extractor.calls == 2

    # 5. Workspace A can download its Private Document PDF.
    pdf_resp_a = client_a.get(f"/api/v1/documents/{sha256}/content")
    assert pdf_resp_a.status_code == 200
    assert pdf_resp_a.content == pdf_bytes

    # 6. Workspace B cannot access Workspace A's audit, list, or Private Document.
    assert client_b.get("/api/v1/fii/audits").json() == []
    assert client_b.get(f"/api/v1/fii/audits/{audit_id}").status_code == 404
    assert client_b.get(f"/api/v1/documents/{sha256}/content").status_code == 404


def test_fii_audit_rejects_non_pdf_uploads() -> None:
    client = TestClient(
        create_app(
            SalomonSettings(document_parser="pdfplumber"),
            repository=InMemoryFIIAuditRepository(),
            document_store=InMemoryDocumentStore(),
            extractor=_StubFIIExtractor(),
        )
    )
    res = client.post(
        "/api/v1/fii/audits",
        files={"file": ("not-a-pdf.txt", b"plain text content", "text/plain")},
    )
    assert res.status_code == 422
