"""Reconciles Anthropic page_location citations with DocumentParser bounding boxes."""

from __future__ import annotations

import re
import unicodedata

from salomon_core.domain import BBoxPrecision
from salomon_core.ports import ParsedDocument

_FULL_PAGE_BBOX: tuple[float, float, float, float] = (0.0, 0.0, 1.0, 1.0)
_MULTI_SPACE_RE = re.compile(r"\s+")
_CURRENCY_RE = re.compile(r"r\$\s*", flags=re.IGNORECASE)


def _normalize_text(raw: str) -> str:
    decomposed = unicodedata.normalize("NFKD", raw)
    ascii_ish = "".join(ch for ch in decomposed if not unicodedata.combining(ch))
    lowered = _CURRENCY_RE.sub("", ascii_ish.lower())
    return _MULTI_SPACE_RE.sub(" ", lowered).strip()


def _bbox_area(bbox: tuple[float, float, float, float]) -> float:
    return max(bbox[2] - bbox[0], 0.0) * max(bbox[3] - bbox[1], 0.0)


def match_citation_bbox(
    parsed_doc: ParsedDocument,
    *,
    page_number: int,
    cited_text: str,
) -> tuple[tuple[float, float, float, float], BBoxPrecision]:
    """Matches `(page_number, cited_text)` to a sub-page block/table or falls back to full page."""
    normalized_quote = _normalize_text(cited_text)
    if not normalized_quote:
        return (_FULL_PAGE_BBOX, "page_fallback")

    candidates: list[tuple[str, tuple[float, float, float, float]]] = []
    for block in parsed_doc.blocks:
        if block.page_number == page_number:
            norm = _normalize_text(block.text)
            if norm:
                candidates.append((norm, block.bbox))

    for table in parsed_doc.tables:
        if table.page_number == page_number:
            joined = " ".join(" ".join(row) for row in table.rows)
            norm = _normalize_text(joined)
            if norm:
                candidates.append((norm, table.bbox))

    if not candidates:
        return (_FULL_PAGE_BBOX, "page_fallback")

    # 1. Exact substring containment (prefer tightest bounding box).
    exact_matches = [
        bbox
        for text, bbox in candidates
        if normalized_quote in text or (len(text) >= 8 and text in normalized_quote)
    ]
    if exact_matches:
        tightest = min(exact_matches, key=_bbox_area)
        return (tightest, "exact_block")

    # 2. High token-overlap match for multi-token citations across table columns/line wraps.
    quote_tokens = {tok for tok in normalized_quote.split(" ") if len(tok) >= 2}
    if len(quote_tokens) >= 2:
        best_score = 0.0
        best_bbox: tuple[float, float, float, float] | None = None
        for text, bbox in candidates:
            cand_tokens = {tok for tok in text.split(" ") if len(tok) >= 2}
            if not cand_tokens:
                continue
            overlap = len(quote_tokens & cand_tokens) / len(quote_tokens)
            if overlap > best_score:
                best_score = overlap
                best_bbox = bbox
        if best_bbox is not None and best_score >= 0.75:
            return (best_bbox, "exact_block")

    return (_FULL_PAGE_BBOX, "page_fallback")
