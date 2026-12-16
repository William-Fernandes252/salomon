"""Tests for pdfplumber adapter, Docling coordinate flipping, and citation bbox matching."""

from types import SimpleNamespace

import pytest

from salomon_core.ports import ParsedBlock, ParsedDocument, ParsedTable
from salomon_parsing.bbox_matcher import match_citation_bbox
from salomon_parsing.docling_adapter import _normalize_bbox
from salomon_parsing.pdfplumber_adapter import PdfPlumberDocumentParser
from salomon_parsing.registry import create_default_registry


def _build_minimal_pdf(text_line: str) -> bytes:
    """Constructs a minimal valid single-page PDF 1.4 byte stream with exact xref offsets."""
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


def test_pdfplumber_parses_synthetic_pdf_into_top_left_bboxes() -> None:
    pdf_bytes = _build_minimal_pdf("HGLG11 Receita Locacao 1000000")
    parser = PdfPlumberDocumentParser()

    parsed = parser.parse_pdf(pdf_bytes, file_name="hglg11.pdf")

    assert parsed.parser_name == "pdfplumber"
    assert parsed.page_count == 1
    assert len(parsed.blocks) >= 1
    assert "HGLG11 Receita Locacao 1000000" in parsed.blocks[0].text
    x0, y0, x1, y1 = parsed.blocks[0].bbox
    assert 0.0 <= x0 < x1 <= 1.0
    assert 0.0 <= y0 < y1 < 0.25


def test_docling_normalize_bbox_flips_bottomleft_origin() -> None:
    page = SimpleNamespace(size=SimpleNamespace(width=600.0, height=800.0))
    bottomleft_bbox = SimpleNamespace(l=60.0, r=300.0, t=720.0, b=680.0, coord_origin="BOTTOMLEFT")
    topleft_bbox = SimpleNamespace(l=60.0, r=300.0, t=80.0, b=120.0, coord_origin="TOPLEFT")

    bl_norm = _normalize_bbox(bottomleft_bbox, page)
    tl_norm = _normalize_bbox(topleft_bbox, page)

    assert bl_norm == pytest.approx(tl_norm)
    assert bl_norm == pytest.approx((0.1, 0.1, 0.5, 0.15))


def test_bbox_matcher_prefers_tightest_exact_block_and_falls_back_cleanly() -> None:
    doc = ParsedDocument(
        parser_name="pdfplumber",
        file_name="relatorio.pdf",
        page_count=1,
        blocks=(
            ParsedBlock(
                page_number=1,
                text="Receita de Locacao: R$ 1.250.000,00",
                bbox=(0.12, 0.30, 0.55, 0.34),
            ),
        ),
        tables=(
            ParsedTable(
                page_number=1,
                rows=(("Receita de Locacao", "R$ 1.250.000,00"),),
                bbox=(0.10, 0.25, 0.90, 0.70),
            ),
        ),
    )

    exact_bbox, exact_precision = match_citation_bbox(
        doc, page_number=1, cited_text="Receita de Locação: R$ 1.250.000,00"
    )
    assert exact_precision == "exact_block"
    assert exact_bbox == (0.12, 0.30, 0.55, 0.34)

    fallback_bbox, fallback_precision = match_citation_bbox(
        doc, page_number=2, cited_text="Valor de mercado R$ 150,00"
    )
    assert fallback_precision == "page_fallback"
    assert fallback_bbox == (0.0, 0.0, 1.0, 1.0)


def test_default_registry_resolves_pdfplumber_and_auto() -> None:
    registry = create_default_registry()
    assert "pdfplumber" in registry.available_parsers()
    assert "docling" in registry.available_parsers()
    assert registry.resolve("pdfplumber").parser_name == "pdfplumber"
    assert registry.resolve("auto").parser_name in {"docling", "pdfplumber"}
