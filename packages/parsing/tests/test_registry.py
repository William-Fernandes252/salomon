"""Tests verifying pluggable DocumentParser registration and swapping without ML deps."""

import pytest

from salomon_core.ports import ParsedBlock, ParsedDocument
from salomon_parsing.registry import create_default_registry


class _InMemoryStubParser:
    @property
    def parser_name(self) -> str:
        return "stub"

    def parse_pdf(self, pdf_bytes: bytes, *, file_name: str) -> ParsedDocument:
        return ParsedDocument(
            parser_name=self.parser_name,
            file_name=file_name,
            page_count=1,
            blocks=(
                ParsedBlock(
                    page_number=1,
                    text=pdf_bytes.decode("utf-8", errors="ignore"),
                    bbox=(0.0, 0.0, 1.0, 1.0),
                ),
            ),
            tables=(),
        )


def test_default_registry_includes_docling() -> None:
    registry = create_default_registry()
    assert "docling" in registry.available_parsers()
    parser = registry.resolve("docling")
    assert parser.parser_name == "docling"


def test_registry_allows_swapping_custom_parser_adapter() -> None:
    registry = create_default_registry()
    registry.register("stub", _InMemoryStubParser)

    parser = registry.resolve("stub")
    parsed = parser.parse_pdf(b"FII report content", file_name="report.pdf")

    assert parsed.parser_name == "stub"
    assert parsed.page_count == 1
    assert parsed.blocks[0].text == "FII report content"


def test_registry_raises_for_unknown_parser() -> None:
    registry = create_default_registry()
    with pytest.raises(KeyError, match="Unknown document parser"):
        registry.resolve("nonexistent")
