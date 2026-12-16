"""Lightweight MIT-licensed pdfplumber adapter implementing the DocumentParser port."""

from io import BytesIO
from typing import Any

import pdfplumber

from salomon_core.ports import ParsedBlock, ParsedDocument, ParsedTable
from salomon_parsing.bbox import clamp_top_left_bbox


class PdfPlumberDocumentParser:
    """Pure-Python DocumentParser backed by pdfplumber with top-left normalized bboxes."""

    @property
    def parser_name(self) -> str:
        return "pdfplumber"

    def parse_pdf(self, pdf_bytes: bytes, *, file_name: str) -> ParsedDocument:
        blocks: list[ParsedBlock] = []
        tables: list[ParsedTable] = []

        with pdfplumber.open(BytesIO(pdf_bytes)) as pdf:
            page_count = max(len(pdf.pages), 1)
            for page_index, page in enumerate(pdf.pages, start=1):
                width = float(getattr(page, "width", 1.0) or 1.0)
                height = float(getattr(page, "height", 1.0) or 1.0)

                for line in page.extract_text_lines(layout=False):
                    text = str(line.get("text", "")).strip()
                    if not text:
                        continue
                    bbox = clamp_top_left_bbox(
                        float(line.get("x0", 0.0)) / width,
                        float(line.get("top", 0.0)) / height,
                        float(line.get("x1", width)) / width,
                        float(line.get("bottom", height)) / height,
                    )
                    blocks.append(ParsedBlock(page_number=page_index, text=text, bbox=bbox))

                for table in page.find_tables():
                    raw_rows: list[list[Any]] = table.extract() or []
                    rows = tuple(tuple(str(cell or "").strip() for cell in row) for row in raw_rows)
                    tb = getattr(table, "bbox", (0.0, 0.0, width, height))
                    bbox = clamp_top_left_bbox(
                        float(tb[0]) / width,
                        float(tb[1]) / height,
                        float(tb[2]) / width,
                        float(tb[3]) / height,
                    )
                    tables.append(ParsedTable(page_number=page_index, rows=rows, bbox=bbox))

        return ParsedDocument(
            parser_name=self.parser_name,
            file_name=file_name,
            page_count=page_count,
            blocks=tuple(blocks),
            tables=tuple(tables),
        )
