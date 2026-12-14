"""Pluggable PDF parsing adapters implementing salomon_core.ports.DocumentParser."""

from salomon_parsing.docling_adapter import DoclingDocumentParser
from salomon_parsing.registry import DocumentParserRegistry, create_default_registry

__all__ = [
    "DoclingDocumentParser",
    "DocumentParserRegistry",
    "create_default_registry",
]
