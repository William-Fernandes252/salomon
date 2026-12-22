"""End-to-end API & CLI tests for Real Estate Underwriting and benchmark endpoints."""

from __future__ import annotations

from datetime import date
from decimal import Decimal

import httpx

import salomon_engine_py as engine
from salomon_api.cli.underwrite_real_estate import main as cli_main
from salomon_api.main import create_app
from salomon_core.benchmarks import (
    B3DistributionsSnapshot,
    B3OhlcvSnapshot,
    B3QuoteSnapshot,
    BenchmarkProvenance,
    FipeZapCityBenchmark,
    FipeZapSnapshot,
    MacroBenchmarkSnapshot,
    PropertySegment,
    TesouroIpcaBondQuote,
    TesouroIpcaCurveSnapshot,
)
from salomon_core.ports import AuthenticatedMember
from salomon_core.real_estate import (
    FiiBenchmarkInput,
    RealEstateUnderwritingInput,
    RealEstateUnderwritingResult,
)
from salomon_core.settings import SalomonSettings


class _HeaderAuth:
    async def authenticate(self, authorization_header: str | None) -> AuthenticatedMember:
        ws = (authorization_header or "Bearer 00000000-0000-0000-0000-000000000001").replace(
            "Bearer ", ""
        )
        return AuthenticatedMember(member_id="member-1", workspace_id=ws, role="owner")


class _StubBenchmarks:
    async def get_macro_snapshot(self) -> MacroBenchmarkSnapshot:
        return MacroBenchmarkSnapshot(
            ipca_12m_pct=Decimal("4.50"),
            focus_ipca_median_pct=Decimal("4.20"),
            selic_target_annual_pct=Decimal("12.25"),
            cdi_annual_pct=Decimal("12.15"),
            tr_annual_pct=Decimal("1.10"),
            provenance=BenchmarkProvenance(
                source="parquet_snapshot",
                dataset="macro_series_vintage",
                as_of_date=date(2026, 12, 18),
            ),
        )

    async def get_tesouro_ipca_curve(self) -> TesouroIpcaCurveSnapshot:
        return TesouroIpcaCurveSnapshot(
            bonds=[
                TesouroIpcaBondQuote(
                    bond_name="Tesouro IPCA+ 2035",
                    maturity_date=date(2035, 8, 15),
                    years_to_maturity=Decimal("8.66"),
                    buy_real_rate_pct=Decimal("6.80"),
                    reference_date=date(2026, 12, 18),
                )
            ],
            provenance=BenchmarkProvenance(
                source="parquet_snapshot",
                dataset="tesouro_ipca_curve",
                as_of_date=date(2026, 12, 18),
            ),
        )

    async def list_fipezap_benchmarks(
        self, *, city: str | None = None, segment: PropertySegment | None = None
    ) -> FipeZapSnapshot:
        return FipeZapSnapshot(
            items=[
                FipeZapCityBenchmark(
                    city=city or "São Paulo",
                    segment=segment or "residential",
                    month="2026-11",
                    avg_sale_price_m2_brl=Decimal("11200.00"),
                    avg_rent_price_m2_brl=Decimal("56.00"),
                    gross_yield_pct=Decimal("6.00"),
                )
            ],
            provenance=BenchmarkProvenance(
                source="parquet_snapshot",
                dataset="fipezap_city_indices",
                as_of_date=date(2026, 11, 1),
            ),
        )

    async def get_b3_quote(self, ticker: str) -> B3QuoteSnapshot | None:
        return B3QuoteSnapshot(
            ticker=ticker.upper(),
            regular_market_price_brl=Decimal("155.00"),
            trailing_monthly_headline_yield_pct=Decimal("0.71"),
            provenance=BenchmarkProvenance(
                source="live_fetch",
                dataset="market_eod_ohlcv",
                as_of_date=date(2026, 12, 18),
            ),
        )

    async def get_b3_ohlcv(self, ticker: str, *, limit: int = 252) -> B3OhlcvSnapshot:
        raise NotImplementedError

    async def get_b3_distributions(
        self, ticker: str, *, limit: int = 60
    ) -> B3DistributionsSnapshot:
        raise NotImplementedError


def _sample_payload() -> dict[str, object]:
    return {
        "name": "Pinheiros 2BR Test",
        "city": "São Paulo",
        "property_segment": "residential",
        "inputs": {
            "purchase_price_brl": "1200000",
            "itbi_pct": "3",
            "notary_registry_pct": "1.5",
            "initial_capex_brl": "40000",
            "down_payment_pct": "20",
            "amortization_system": "sac",
            "loan_term_months": 360,
            "interest_rate_annual_pct": "10.5",
            "loan_indexer": "tr",
            "tr_annual_pct": "1.1",
            "monthly_loan_insurance_and_admin_brl": "100",
            "monthly_gross_rent_brl": "6000",
            "rent_growth_annual_pct": "4.5",
            "vacancy_allowance_pct": "8.33",
            "property_management_pct": "8",
            "maintenance_reserve_pct": "5",
            "property_tax_annual_brl": "4800",
            "monthly_condo_fee_brl": "1100",
            "landlord_pays_iptu_condo_year_round": False,
            "rental_tax_mode": "marginal_rate",
            "marginal_rental_tax_pct": "27.5",
            "holding_period_years": 10,
            "expected_appreciation_annual_pct": "4.5",
            "selling_brokerage_pct": "6",
            "apply_residential_rollover_exemption": False,
            "expected_ipca_annual_pct": "4.5",
            "selic_cdi_annual_pct": "12.15",
            "tesouro_ipca_real_rate_pct": "6.8",
            "tesouro_b3_custody_fee_pct": "0.20",
            "fii_benchmarks": [
                {
                    "ticker": "HGLG11",
                    "monthly_recurring_yield_pct": "0.75",
                    "expected_price_appreciation_annual_pct": "4.5",
                    "yield_source": "manual_recurring",
                },
                {
                    "ticker": "KNRI11",
                    "monthly_recurring_yield_pct": "0.68",
                    "expected_price_appreciation_annual_pct": "4.5",
                    "yield_source": "unverified_headline_yield",
                },
            ],
            "fipezap_reference": {
                "area_sqm": "90",
                "avg_sale_price_m2_brl": "11200",
                "avg_rent_price_m2_brl": "56",
                "gross_yield_pct": "6.00",
            },
        },
    }


def test_pyo3_bridge_round_trip() -> None:
    uw_input = RealEstateUnderwritingInput(
        purchase_price_brl=Decimal("1000000"),
        monthly_gross_rent_brl=Decimal("5000"),
        selic_cdi_annual_pct=Decimal("11.0"),
        fii_benchmarks=[
            FiiBenchmarkInput(
                ticker="HGLG11",
                monthly_recurring_yield_pct=Decimal("0.75"),
                expected_price_appreciation_annual_pct=Decimal("4.5"),
                yield_source="manual_recurring",
            )
        ],
    )
    raw = engine.underwrite_br_real_estate_json(uw_input.model_dump_json())
    result = RealEstateUnderwritingResult.model_validate_json(raw)
    assert result.property_leg.irr_status == "converged"
    assert len(result.calculation_hash) == 64


async def test_real_estate_preview_crud_and_workspace_isolation() -> None:
    app = create_app(
        SalomonSettings(storage_backend="memory"),
        auth_provider=_HeaderAuth(),
        benchmark_reader=_StubBenchmarks(),
    )
    ws_a = {"Authorization": "Bearer 00000000-0000-0000-0000-000000000001"}
    ws_b = {"Authorization": "Bearer 00000000-0000-0000-0000-000000000002"}

    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app), base_url="http://test"
    ) as client:
        # Preview is stateless
        prev = await client.post(
            "/api/v1/real-estate/underwritings/preview",
            json=_sample_payload(),
            headers=ws_a,
        )
        assert prev.status_code == 200
        prev_body = prev.json()
        assert any("unverified_headline_yield" in w for w in prev_body["warnings"])
        assert len(prev_body["result"]["fii_legs"]) == 2
        assert (await client.get("/api/v1/real-estate/underwritings", headers=ws_a)).json() == []

        # Create persists immutable snapshot
        created = await client.post(
            "/api/v1/real-estate/underwritings",
            json=_sample_payload(),
            headers=ws_a,
        )
        assert created.status_code == 201
        uw_id = created.json()["underwriting_id"]
        assert created.json()["calculation_hash"] == prev_body["result"]["calculation_hash"]

        # Workspace B cannot read or delete Workspace A's underwriting
        assert (
            await client.get(f"/api/v1/real-estate/underwritings/{uw_id}", headers=ws_b)
        ).status_code == 404
        assert (
            await client.delete(f"/api/v1/real-estate/underwritings/{uw_id}", headers=ws_b)
        ).status_code == 404

        # Workspace A can list, fetch, and delete
        listed = await client.get("/api/v1/real-estate/underwritings", headers=ws_a)
        assert len(listed.json()) == 1
        assert (
            await client.delete(f"/api/v1/real-estate/underwritings/{uw_id}", headers=ws_a)
        ).status_code == 204
        assert (await client.get("/api/v1/real-estate/underwritings", headers=ws_a)).json() == []

        # Benchmark endpoints
        assert (await client.get("/api/v1/benchmarks/macro")).json()[
            "selic_target_annual_pct"
        ] == "12.25"
        assert (await client.get("/api/v1/benchmarks/tesouro-ipca")).json()["bonds"][0][
            "buy_real_rate_pct"
        ] == "6.80"
        assert (await client.get("/api/v1/benchmarks/fipezap?city=S%C3%A3o+Paulo")).json()["items"][
            0
        ]["gross_yield_pct"] == "6.00"
        assert (await client.get("/api/v1/benchmarks/fii-quotes/HGLG11")).json()[
            "yield_label"
        ] == "unverified_headline_yield"


def test_cli_underwrite_real_estate_exits_cleanly() -> None:
    assert cli_main(["--years", "5", "--json"]) == 0
