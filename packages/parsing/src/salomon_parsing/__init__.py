"""Pluggable PDF parsing adapters implementing salomon_core.ports.DocumentParser."""

from salomon_parsing.bbox_matcher import match_citation_bbox
from salomon_parsing.docling_adapter import DoclingDocumentParser
from salomon_parsing.pdfplumber_adapter import PdfPlumberDocumentParser
from salomon_parsing.registry import DocumentParserRegistry, create_default_registry

__all__ = [
    "DoclingDocumentParser",
    "DocumentParserRegistry",
    "PdfPlumberDocumentParser",
    "create_default_registry",
    "match_citation_bbox",
]
