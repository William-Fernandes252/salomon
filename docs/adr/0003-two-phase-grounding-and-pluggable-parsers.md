---
status: accepted
---

# Two-Phase Grounded Extraction and Pluggable Document Parsers

Regulatory and private PDF ingestion splits LLM extraction into two phases—Phase 1 extracts verbatim cited passages via Anthropic's Citations API, and Phase 2 compiles those passages into strict JSON Schemas via `output_config.format`—because Anthropic API `v2026-10-21` rejects concurrent `citations.enabled=true` and `output_config.format` with HTTP 400. Local PDF layout, table, and coordinate extraction sits behind a narrow `DocumentParser` port in `packages/core`, resolved by default through `SALOMON_DOCUMENT_PARSER=auto`: MIT-licensed **Docling** (isolated in an optional `salomon-parsing[docling]` dependency group) when installed, otherwise the lightweight MIT-licensed **pdfplumber** adapter, instead of AGPL-3.0 PyMuPDF. An explicit `docling` selection stays strict and fails loudly when the extra is missing.

## Considered Options

- **Single-call extraction with prompt-engineered JSON**: Halves API calls, but loses API-enforced grammar guarantees and increases format drift on nested financial schemas.
- **PyMuPDF (default)**: Very lightweight on CPU, but AGPL-3.0 conflicts with Salomon's MIT core license when hosted or distributed, and its rule/vector heuristics struggle on borderless Brazilian FII *Relatório Gerencial* tables.
- **MinerU / Marker**: Strong on dense or scanned documents, but MinerU favors GPU acceleration and Marker carries GPL-3.0 + RAIL-M weight restrictions.

## Consequences

- Every `GroundedMetric` with `status == "verified"` links back to deterministic normalized `[x0, y0, x1, y1]` bounding boxes without copyleft conflicts in the MIT core.
- Alternative parsers (`pypdfium2 + pdfplumber`, MinerU, cloud OCR) can be evaluated or swapped via configuration by implementing the single `DocumentParser` protocol without modifying callers.
- Two sequential LLM calls per document are offset by executing batch ingestion through the Message Batches API (50% discount) with 1-hour prompt caching.
- **Amendment (FII audit slice):** the default moved from `docling` to `auto` so `uv sync` and Tier 1 CI stay fast without the heavy Docling extra, while self-hosters who install `[docling]` still get it automatically. Clients (web UI, CLI) omit the parser and let the server default decide.
