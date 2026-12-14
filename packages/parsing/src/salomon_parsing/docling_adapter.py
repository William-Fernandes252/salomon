"""MIT-licensed Docling adapter implementing the DocumentParser port."""

from io import BytesIO
from typing import Any

from salomon_core.ports import ParsedBlock, ParsedDocument, ParsedTable


class DoclingDocumentParser:
    """Default DocumentParser backed by IBM Docling (install via `salomon-parsing[docling]`)."""

    @property
    def parser_name(self) -> str:
        return "docling"

    def parse_pdf(self, pdf_bytes: bytes, *, file_name: str) -> ParsedDocument:
        try:
            from docling.datamodel.base_models import DocumentStream  # ty: ignore[import-not-found]
            from docling.document_converter import DocumentConverter  # ty: ignore[import-not-found]
        except ImportError as exc:
            msg = (
                "Docling adapter requires the optional dependency group. "
                "Install with: uv sync --extra docling (inside packages/parsing)."
            )
            raise RuntimeError(msg) from exc

        converter: Any = DocumentConverter()
        stream = DocumentStream(name=file_name, stream=BytesIO(pdf_bytes))
        result = converter.convert(stream)
        doc = result.document

        pages = getattr(doc, "pages", {})
        page_count = max(len(pages), 1)
        blocks: list[ParsedBlock] = []
        tables: list[ParsedTable] = []

        for text_item in getattr(doc, "texts", []):
            prov_list = getattr(text_item, "prov", [])
            if not prov_list:
                continue
            prov = prov_list[0]
            page_no = int(getattr(prov, "page_no", 1))
            bbox = _normalize_bbox(getattr(prov, "bbox", None), pages.get(page_no))
            text = str(getattr(text_item, "text", "")).strip()
            if text:
                blocks.append(ParsedBlock(page_number=page_no, text=text, bbox=bbox))

        for table_item in getattr(doc, "tables", []):
            prov_list = getattr(table_item, "prov", [])
            page_no = int(getattr(prov_list[0], "page_no", 1)) if prov_list else 1
            bbox = (
                _normalize_bbox(getattr(prov_list[0], "bbox", None), pages.get(page_no))
                if prov_list
                else (0.0, 0.0, 1.0, 1.0)
            )
            grid = getattr(getattr(table_item, "data", None), "grid", [])
            rows = tuple(
                tuple(str(getattr(cell, "text", "")).strip() for cell in row) for row in grid
            )
            tables.append(ParsedTable(page_number=page_no, rows=rows, bbox=bbox))

        return ParsedDocument(
            parser_name=self.parser_name,
            file_name=file_name,
            page_count=page_count,
            blocks=tuple(blocks),
            tables=tuple(tables),
        )


def _normalize_bbox(bbox: Any, page: Any) -> tuple[float, float, float, float]:
    """Converts parser coordinates into normalized [0.0, 1.0] [x0, y0, x1, y1] bounds."""
    if bbox is None:
        return (0.0, 0.0, 1.0, 1.0)

    size = getattr(page, "size", None)
    width = float(getattr(size, "width", 1.0) or 1.0)
    height = float(getattr(size, "height", 1.0) or 1.0)

    left = float(getattr(bbox, "l", 0.0)) / width
    right = float(getattr(bbox, "r", width)) / width
    top = float(getattr(bbox, "t", 0.0)) / height
    bottom = float(getattr(bbox, "b", height)) / height

    x0 = min(max(min(left, right), 0.0), 1.0)
    x1 = min(max(max(left, right), 0.0), 1.0)
    y0 = min(max(min(top, bottom), 0.0), 1.0)
    y1 = min(max(max(top, bottom), 0.0), 1.0)
    return (x0, y0, x1, y1)
