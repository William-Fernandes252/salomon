---
status: accepted
---

# Two-Phase Grounded Extraction and Pluggable Document Parsers

Regulatory and private PDF ingestion splits LLM extraction into two phases—Phase 1 extracts verbatim cited passages via Anthropic's Citations API, and Phase 2 compiles those passages into strict JSON Schemas via `output_config.format`—because Anthropic API `v2026-10-21` rejects concurrent `citations.enabled=true` and `output_config.format` with HTTP 400. Local PDF layout, table, and coordinate extraction sits behind a narrow `DocumentParser` port in `packages/core`, defaulting to MIT-licensed **Docling** (isolated in an optional `salomon-parsing[docling]` dependency group) instead of AGPL-3.0 PyMuPDF.

## Considered Options

- **Single-call extraction with prompt-engineered JSON**: Halves API calls, but loses API-enforced grammar guarantees and increases format drift on nested financial schemas.
- **PyMuPDF (default)**: Very lightweight on CPU, but AGPL-3.0 conflicts with Salomon's MIT core license when hosted or distributed, and its rule/vector heuristics struggle on borderless Brazilian FII *Relatório Gerencial* tables.
- **MinerU / Marker**: Strong on dense or scanned documents, but MinerU favors GPU acceleration and Marker carries GPL-3.0 + RAIL-M weight restrictions.

## Consequences

- Every `GroundedMetric` with `status == "verified"` links back to deterministic normalized `[x0, y0, x1, y1]` bounding boxes without copyleft conflicts in the MIT core.
- Alternative parsers (`pypdfium2 + pdfplumber`, MinerU, cloud OCR) can be evaluated or swapped via configuration by implementing the single `DocumentParser` protocol without modifying callers.
- Two sequential LLM calls per document are offset by executing batch ingestion through the Message Batches API (50% discount) with 1-hour prompt caching.
