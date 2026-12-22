"""Brapi B3 quotes/OHLCV/distributions adapter with Valkey + in-memory TTL fallback."""

from __future__ import annotations

import json
import logging
import time
from datetime import UTC, date, datetime, timedelta
from decimal import Decimal, InvalidOperation
from typing import Any

import httpx
from redis.asyncio import Redis

from salomon_core.benchmarks import (
    B3DistributionEvent,
    B3DistributionsSnapshot,
    B3OhlcvBar,
    B3OhlcvSnapshot,
    B3QuoteSnapshot,
    BenchmarkProvenance,
)

BRAPI_BASE_URL = "https://brapi.dev/api/quote/{ticker}"
logger = logging.getLogger("salomon.market_data.brapi")


def _dec(raw: Any) -> Decimal | None:
    if raw is None or isinstance(raw, bool):
        return None
    try:
        return Decimal(str(raw))
    except InvalidOperation:
        return None


def _parse_iso_date(raw: Any) -> date | None:
    if raw is None:
        return None
    if isinstance(raw, (int, float)):
        return datetime.fromtimestamp(raw, tz=UTC).date()
    if isinstance(raw, str) and len(raw) >= 10:
        try:
            return date.fromisoformat(raw[:10])
        except ValueError:
            return None
    return None


class _TtlCache:
    """Valkey 8 async JSON cache with transparent in-memory TTL fallback."""

    def __init__(self, *, valkey_url: str | None, ttl_seconds: int) -> None:
        self._valkey_url = valkey_url
        self._ttl_seconds = ttl_seconds
        self._memory: dict[str, tuple[float, str]] = {}

    async def get(self, key: str) -> str | None:
        if self._ttl_seconds <= 0:
            return None
        if self._valkey_url:
            client: Redis | None = None
            try:
                client = Redis.from_url(self._valkey_url, decode_responses=True)
                cached = await client.get(key)
                if isinstance(cached, str):
                    return cached
            except Exception as exc:
                logger.debug("Valkey cache get failed, using memory fallback: %s", exc)
            finally:
                if client is not None:
                    await client.aclose()

        entry = self._memory.get(key)
        if entry is None:
            return None
        expires_at, payload = entry
        if time.monotonic() >= expires_at:
            self._memory.pop(key, None)
            return None
        return payload

    async def set(self, key: str, payload: str) -> None:
        if self._ttl_seconds <= 0:
            return
        self._memory[key] = (time.monotonic() + self._ttl_seconds, payload)
        if self._valkey_url:
            client: Redis | None = None
            try:
                client = Redis.from_url(self._valkey_url, decode_responses=True)
                await client.set(key, payload, ex=self._ttl_seconds)
            except Exception as exc:
                logger.debug("Valkey cache set failed, using memory fallback: %s", exc)
            finally:
                if client is not None:
                    await client.aclose()


class BrapiClient:
    """Async B3 market data client strictly separating prices from cash distributions."""

    def __init__(
        self,
        *,
        api_token: str | None = None,
        valkey_url: str | None = None,
        cache_ttl_seconds: int = 900,
        http_client: httpx.AsyncClient | None = None,
        timeout_seconds: float = 15.0,
    ) -> None:
        self._api_token = api_token
        self._client = http_client
        self._timeout = timeout_seconds
        self._cache = _TtlCache(valkey_url=valkey_url, ttl_seconds=cache_ttl_seconds)

    async def _fetch_raw_payload(
        self, ticker: str, *, include_dividends: bool = True
    ) -> dict[str, Any]:
        normalized = ticker.strip().upper()
        cache_key = f"salomon:brapi:{normalized}:div={int(include_dividends)}"
        cached = await self._cache.get(cache_key)
        if cached is not None:
            parsed = json.loads(cached)
            if isinstance(parsed, dict):
                return parsed

        params: dict[str, str] = {
            "range": "1y",
            "interval": "1d",
            "dividends": "true" if include_dividends else "false",
        }
        if self._api_token:
            params["token"] = self._api_token

        url = BRAPI_BASE_URL.format(ticker=normalized)
        if self._client is not None:
            response = await self._client.get(url, params=params, timeout=self._timeout)
            response.raise_for_status()
            payload = response.json()
        else:
            async with httpx.AsyncClient(timeout=self._timeout) as client:
                response = await client.get(url, params=params)
                response.raise_for_status()
                payload = response.json()

        results = payload.get("results") if isinstance(payload, dict) else None
        if not isinstance(results, list) or not results or not isinstance(results[0], dict):
            msg = f"No Brapi data returned for ticker '{normalized}'."
            raise LookupError(msg)

        item = results[0]
        await self._cache.set(cache_key, json.dumps(item))
        return item

    async def fetch_bundle(
        self, ticker: str
    ) -> tuple[B3QuoteSnapshot, list[B3OhlcvBar], list[B3DistributionEvent]]:
        """Fetches quote, split-separated OHLCV bars, and cash distributions in one call."""
        normalized = ticker.strip().upper()
        raw = await self._fetch_raw_payload(normalized, include_dividends=True)

        price = _dec(raw.get("regularMarketPrice"))
        if price is None or price <= Decimal("0"):
            msg = f"Brapi quote missing positive price for '{normalized}'."
            raise LookupError(msg)

        raw_bars = raw.get("historicalDataPrice") or []
        bars: list[B3OhlcvBar] = []
        for entry in raw_bars:
            if not isinstance(entry, dict):
                continue
            trading_date = _parse_iso_date(entry.get("date"))
            close_unadj = _dec(entry.get("close"))
            if trading_date is None or close_unadj is None or close_unadj < Decimal("0"):
                continue
            close_adj = _dec(entry.get("adjustedClose")) or close_unadj
            bars.append(
                B3OhlcvBar(
                    ticker=normalized,
                    trading_date=trading_date,
                    open_brl=_dec(entry.get("open")) or close_unadj,
                    high_brl=_dec(entry.get("high")) or close_unadj,
                    low_brl=_dec(entry.get("low")) or close_unadj,
                    close_unadjusted_brl=close_unadj,
                    close_split_adjusted_brl=close_adj,
                    volume=int(entry.get("volume") or 0),
                )
            )
        bars.sort(key=lambda b: b.trading_date)

        div_data = raw.get("dividendsData") or {}
        cash_divs = div_data.get("cashDividends") if isinstance(div_data, dict) else []
        events: list[B3DistributionEvent] = []
        if isinstance(cash_divs, list):
            for entry in cash_divs:
                if not isinstance(entry, dict):
                    continue
                pay_date = _parse_iso_date(entry.get("paymentDate") or entry.get("approvedOn"))
                amount = _dec(entry.get("rate"))
                if pay_date is None or amount is None or amount < Decimal("0"):
                    continue
                events.append(
                    B3DistributionEvent(
                        ticker=normalized,
                        payment_date=pay_date,
                        ex_date=_parse_iso_date(entry.get("lastDatePrior")),
                        amount_per_share_brl=amount,
                        event_type=str(entry.get("label") or "distribution").lower(),
                    )
                )
        events.sort(key=lambda e: e.payment_date)

        cutoff = date.today() - timedelta(days=365)
        trailing_12m = sum(
            (e.amount_per_share_brl for e in events if e.payment_date >= cutoff),
            start=Decimal("0"),
        )
        trailing_monthly_yield_pct = (
            ((trailing_12m / Decimal("12") / price) * Decimal("100")).quantize(Decimal("0.0001"))
            if trailing_12m > Decimal("0")
            else None
        )

        quoted_at_raw = raw.get("regularMarketTime")
        quoted_at: datetime | None = None
        if isinstance(quoted_at_raw, str):
            try:
                quoted_at = datetime.fromisoformat(quoted_at_raw.replace("Z", "+00:00"))
            except ValueError:
                quoted_at = None

        quote = B3QuoteSnapshot(
            ticker=normalized,
            short_name=str(raw["shortName"]) if raw.get("shortName") else None,
            regular_market_price_brl=price.quantize(Decimal("0.01")),
            split_adjusted_price_brl=bars[-1].close_split_adjusted_brl.quantize(Decimal("0.01"))
            if bars
            else None,
            quoted_at=quoted_at,
            trailing_12m_distributions_brl=trailing_12m.quantize(Decimal("0.0001"))
            if trailing_12m > Decimal("0")
            else None,
            trailing_monthly_headline_yield_pct=trailing_monthly_yield_pct,
            yield_label="unverified_headline_yield",
            provenance=BenchmarkProvenance(
                source="live_fetch",
                dataset="market_eod_ohlcv",
                as_of_date=quoted_at.date() if quoted_at else date.today(),
                stale=False,
                detail="Fetched from Brapi REST API; trailing yield is unverified headline distribution.",
            ),
        )
        return (quote, bars, events)

    async def get_ohlcv_snapshot(self, ticker: str, *, limit: int = 252) -> B3OhlcvSnapshot:
        _, bars, _ = await self.fetch_bundle(ticker)
        sliced = bars[-limit:]
        return B3OhlcvSnapshot(
            ticker=ticker.strip().upper(),
            bars=sliced,
            provenance=BenchmarkProvenance(
                source="live_fetch",
                dataset="market_eod_ohlcv",
                as_of_date=sliced[-1].trading_date if sliced else None,
                stale=False,
            ),
        )

    async def get_distributions_snapshot(
        self, ticker: str, *, limit: int = 60
    ) -> B3DistributionsSnapshot:
        _, _, events = await self.fetch_bundle(ticker)
        sliced = events[-limit:]
        return B3DistributionsSnapshot(
            ticker=ticker.strip().upper(),
            events=sliced,
            provenance=BenchmarkProvenance(
                source="live_fetch",
                dataset="market_eod_ohlcv",
                as_of_date=sliced[-1].payment_date if sliced else None,
                stale=False,
            ),
        )
