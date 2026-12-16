"""Registry enabling runtime selection and swapping of DocumentParser adapters (SOLID OCP/DIP)."""

from collections.abc import Callable
from importlib.util import find_spec

from salomon_core.ports import DocumentParser
from salomon_parsing.docling_adapter import DoclingDocumentParser
from salomon_parsing.pdfplumber_adapter import PdfPlumberDocumentParser

ParserFactory = Callable[[], DocumentParser]


class DocumentParserRegistry:
    """Maps configuration keys (e.g., 'docling', 'pdfplumber') to DocumentParser factories."""

    def __init__(self) -> None:
        self._factories: dict[str, ParserFactory] = {}

    def register(self, name: str, factory: ParserFactory) -> None:
        normalized = name.strip().lower()
        if not normalized:
            msg = "Parser name must be non-empty."
            raise ValueError(msg)
        self._factories[normalized] = factory

    def resolve(self, name: str) -> DocumentParser:
        normalized = name.strip().lower()
        if normalized == "auto":
            return self.resolve_auto()

        factory = self._factories.get(normalized)
        if factory is None:
            available = ", ".join(sorted(self._factories)) or "<none>"
            msg = f"Unknown document parser '{name}'. Registered parsers: {available}"
            raise KeyError(msg)
        return factory()

    def resolve_auto(self) -> DocumentParser:
        """Uses Docling when optional dependencies are installed, otherwise pdfplumber."""
        if "docling" in self._factories and find_spec("docling") is not None:
            return self._factories["docling"]()
        if "pdfplumber" in self._factories:
            return self._factories["pdfplumber"]()
        msg = "No runnable DocumentParser adapter registered."
        raise RuntimeError(msg)

    def available_parsers(self) -> tuple[str, ...]:
        return tuple(sorted(self._factories))


def create_default_registry() -> DocumentParserRegistry:
    """Creates a registry pre-populated with MIT-compatible built-in parser adapters."""
    registry = DocumentParserRegistry()
    registry.register("docling", DoclingDocumentParser)
    registry.register("pdfplumber", PdfPlumberDocumentParser)
    return registry
