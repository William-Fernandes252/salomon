"""Atomic Parquet snapshot publisher used exclusively by apps/worker (ADR-0006)."""

from __future__ import annotations

import os
import tempfile
from pathlib import Path

import duckdb

from salomon_core.benchmarks import (
    B3DistributionEvent,
    B3OhlcvBar,
    FipeZapCityBenchmark,
    MacroSeriesPoint,
    TesouroIpcaBondQuote,
)
from salomon_core.ports import DocumentStore

DATASET_MACRO = "macro_series_vintage"
DATASET_TESOURO = "tesouro_ipca_curve"
DATASET_FIPEZAP = "fipezap_city_indices"
DATASET_B3_OHLCV = "market_eod_ohlcv"
DATASET_B3_DISTRIBUTIONS = "market_b3_distributions"


class ParquetSnapshotPublisher:
    """Sole writer producing atomic Parquet snapshots under `public/parquet/<dataset>/`."""

    def __init__(
        self,
        *,
        local_dir: str | Path,
        document_store: DocumentStore | None = None,
    ) -> None:
        self._local_dir = Path(local_dir)
        self._document_store = document_store

    def _target_path(self, dataset: str) -> Path:
        return self._local_dir / dataset / "latest.parquet"

    async def _publish_parquet_bytes(self, dataset: str, data: bytes) -> Path:
        target = self._target_path(dataset)
        target.parent.mkdir(parents=True, exist_ok=True)
        fd, tmp_name = tempfile.mkstemp(prefix=f".{dataset}-", suffix=".parquet", dir=target.parent)
        try:
            with os.fdopen(fd, "wb") as fh:
                fh.write(data)
            os.replace(tmp_name, target)
        except Exception:
            Path(tmp_name).unlink(missing_ok=True)
            raise

        if self._document_store is not None:
            key = f"public/parquet/{dataset}/latest.parquet"
            await self._document_store.put_bytes(
                key, data, content_type="application/vnd.apache.parquet"
            )
        return target

    async def write_macro_series(self, points: list[MacroSeriesPoint]) -> Path:
        """Atomically writes macro series points to `macro_series_vintage/latest.parquet`."""
        with tempfile.TemporaryDirectory() as tmp:
            out_path = Path(tmp) / "latest.parquet"
            con = duckdb.connect(":memory:")
            try:
                con.execute(
                    """
                    CREATE TABLE macro (
                        series_id VARCHAR,
                        observation_date DATE,
                        vintage_date DATE,
                        series_value VARCHAR
                    )
                    """
                )
                if points:
                    con.executemany(
                        "INSERT INTO macro VALUES (?, ?, ?, ?)",
                        [
                            (
                                p.series_id,
                                p.observation_date,
                                p.vintage_date,
                                str(p.series_value),
                            )
                            for p in points
                        ],
                    )
                con.execute(f"COPY macro TO '{out_path.as_posix()}' (FORMAT PARQUET)")
            finally:
                con.close()
            return await self._publish_parquet_bytes(DATASET_MACRO, out_path.read_bytes())

    async def write_tesouro_curve(self, bonds: list[TesouroIpcaBondQuote]) -> Path:
        """Atomically writes Tesouro IPCA+ bonds to `tesouro_ipca_curve/latest.parquet`."""
        with tempfile.TemporaryDirectory() as tmp:
            out_path = Path(tmp) / "latest.parquet"
            con = duckdb.connect(":memory:")
            try:
                con.execute(
                    """
                    CREATE TABLE tesouro (
                        bond_name VARCHAR,
                        maturity_date DATE,
                        years_to_maturity VARCHAR,
                        buy_real_rate_pct VARCHAR,
                        sell_real_rate_pct VARCHAR,
                        unit_price_brl VARCHAR,
                        reference_date DATE
                    )
                    """
                )
                if bonds:
                    con.executemany(
                        "INSERT INTO tesouro VALUES (?, ?, ?, ?, ?, ?, ?)",
                        [
                            (
                                b.bond_name,
                                b.maturity_date,
                                str(b.years_to_maturity),
                                str(b.buy_real_rate_pct),
                                str(b.sell_real_rate_pct)
                                if b.sell_real_rate_pct is not None
                                else None,
                                str(b.unit_price_brl) if b.unit_price_brl is not None else None,
                                b.reference_date,
                            )
                            for b in bonds
                        ],
                    )
                con.execute(f"COPY tesouro TO '{out_path.as_posix()}' (FORMAT PARQUET)")
            finally:
                con.close()
            return await self._publish_parquet_bytes(DATASET_TESOURO, out_path.read_bytes())

    async def write_fipezap_benchmarks(self, items: list[FipeZapCityBenchmark]) -> Path:
        """Atomically writes FipeZAP benchmarks to `fipezap_city_indices/latest.parquet`."""
        with tempfile.TemporaryDirectory() as tmp:
            out_path = Path(tmp) / "latest.parquet"
            con = duckdb.connect(":memory:")
            try:
                con.execute(
                    """
                    CREATE TABLE fipezap (
                        city VARCHAR,
                        segment VARCHAR,
                        month VARCHAR,
                        avg_sale_price_m2_brl VARCHAR,
                        avg_rent_price_m2_brl VARCHAR,
                        gross_yield_pct VARCHAR
                    )
                    """
                )
                if items:
                    con.executemany(
                        "INSERT INTO fipezap VALUES (?, ?, ?, ?, ?, ?)",
                        [
                            (
                                i.city,
                                i.segment,
                                i.month,
                                str(i.avg_sale_price_m2_brl)
                                if i.avg_sale_price_m2_brl is not None
                                else None,
                                str(i.avg_rent_price_m2_brl)
                                if i.avg_rent_price_m2_brl is not None
                                else None,
                                str(i.gross_yield_pct) if i.gross_yield_pct is not None else None,
                            )
                            for i in items
                        ],
                    )
                con.execute(f"COPY fipezap TO '{out_path.as_posix()}' (FORMAT PARQUET)")
            finally:
                con.close()
            return await self._publish_parquet_bytes(DATASET_FIPEZAP, out_path.read_bytes())

    async def write_b3_market_data(
        self,
        *,
        bars: list[B3OhlcvBar],
        distributions: list[B3DistributionEvent],
    ) -> tuple[Path, Path]:
        """Atomically writes B3 OHLCV and separate cash-distribution Parquet snapshots."""
        with tempfile.TemporaryDirectory() as tmp:
            ohlcv_path = Path(tmp) / "ohlcv.parquet"
            dist_path = Path(tmp) / "dist.parquet"
            con = duckdb.connect(":memory:")
            try:
                con.execute(
                    """
                    CREATE TABLE ohlcv (
                        ticker VARCHAR,
                        trading_date DATE,
                        open_brl VARCHAR,
                        high_brl VARCHAR,
                        low_brl VARCHAR,
                        close_unadjusted_brl VARCHAR,
                        close_split_adjusted_brl VARCHAR,
                        volume BIGINT
                    )
                    """
                )
                if bars:
                    con.executemany(
                        "INSERT INTO ohlcv VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                        [
                            (
                                b.ticker.upper(),
                                b.trading_date,
                                str(b.open_brl),
                                str(b.high_brl),
                                str(b.low_brl),
                                str(b.close_unadjusted_brl),
                                str(b.close_split_adjusted_brl),
                                b.volume,
                            )
                            for b in bars
                        ],
                    )
                con.execute(f"COPY ohlcv TO '{ohlcv_path.as_posix()}' (FORMAT PARQUET)")

                con.execute(
                    """
                    CREATE TABLE dist (
                        ticker VARCHAR,
                        payment_date DATE,
                        ex_date DATE,
                        amount_per_share_brl VARCHAR,
                        event_type VARCHAR
                    )
                    """
                )
                if distributions:
                    con.executemany(
                        "INSERT INTO dist VALUES (?, ?, ?, ?, ?)",
                        [
                            (
                                d.ticker.upper(),
                                d.payment_date,
                                d.ex_date,
                                str(d.amount_per_share_brl),
                                d.event_type,
                            )
                            for d in distributions
                        ],
                    )
                con.execute(f"COPY dist TO '{dist_path.as_posix()}' (FORMAT PARQUET)")
            finally:
                con.close()

            p_ohlcv = await self._publish_parquet_bytes(DATASET_B3_OHLCV, ohlcv_path.read_bytes())
            p_dist = await self._publish_parquet_bytes(
                DATASET_B3_DISTRIBUTIONS, dist_path.read_bytes()
            )
            return (p_ohlcv, p_dist)
