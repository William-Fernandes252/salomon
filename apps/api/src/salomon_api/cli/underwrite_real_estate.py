"""CLI runner to execute a deterministic direct Brazilian real estate underwriting run."""

from __future__ import annotations

import argparse
import sys
from collections.abc import Sequence
from decimal import Decimal
from pathlib import Path
from typing import Literal

from rich.console import Console
from rich.table import Table

import salomon_engine_py as engine
from salomon_core.real_estate import (
    FiiBenchmarkInput,
    RealEstateUnderwritingInput,
    RealEstateUnderwritingResult,
)


def _render_rich_summary(
    result: RealEstateUnderwritingResult,
    console: Console,
) -> None:
    table = Table(title="Real Estate Underwriting — Opportunity-Cost Comparison")
    table.add_column("Leg", style="bold")
    table.add_column("Initial Outlay")
    table.add_column("Total Top-Ups")
    table.add_column("Real Terminal Wealth")
    table.add_column("Nominal IRR")
    table.add_column("Real IRR")
    table.add_column("Real Spread vs. IPCA+")

    for leg in [result.property_leg, result.tesouro_leg, *result.fii_legs]:
        table.add_row(
            leg.label,
            f"R$ {leg.initial_equity_outlay_brl}",
            f"R$ {leg.total_out_of_pocket_brl}",
            f"R$ {leg.real_terminal_net_wealth_brl}",
            f"{leg.nominal_net_irr_pct}%"
            if leg.nominal_net_irr_pct is not None
            else leg.irr_status,
            f"{leg.real_net_irr_pct}%" if leg.real_net_irr_pct is not None else leg.irr_status,
            f"{leg.real_spread_vs_tesouro_pct} pp"
            if leg.real_spread_vs_tesouro_pct is not None
            else "N/A",
        )
    console.print(table)
    console.print(f"[dim]Calculation Hash:[/dim] {result.calculation_hash}")


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="underwrite-real-estate")
    parser.add_argument(
        "--input-json",
        type=Path,
        default=None,
        help="Optional path to a JSON file matching RealEstateUnderwritingInput.",
    )
    parser.add_argument("--price", type=Decimal, default=Decimal("1000000"))
    parser.add_argument("--down-payment-pct", type=Decimal, default=Decimal("20"))
    parser.add_argument("--rent", type=Decimal, default=Decimal("5000"))
    parser.add_argument(
        "--system",
        choices=("cash", "sac", "price"),
        default="sac",
    )
    parser.add_argument("--years", type=int, default=10)
    parser.add_argument("--rate-pct", type=Decimal, default=Decimal("10.5"))
    parser.add_argument("--ipca-pct", type=Decimal, default=Decimal("4.5"))
    parser.add_argument("--tesouro-real-pct", type=Decimal, default=Decimal("6.5"))
    parser.add_argument("--selic-pct", type=Decimal, default=Decimal("11.0"))
    parser.add_argument("--fii-ticker", type=str, default="HGLG11")
    parser.add_argument("--fii-monthly-yield-pct", type=Decimal, default=Decimal("0.75"))
    parser.add_argument("--json", action="store_true", help="Print full JSON result payload.")
    args = parser.parse_args(argv)

    if args.input_json is not None:
        if not args.input_json.is_file():
            sys.stderr.write(f"Input file not found: {args.input_json}\n")
            return 2
        uw_input = RealEstateUnderwritingInput.model_validate_json(
            args.input_json.read_text(encoding="utf-8")
        )
    else:
        system: Literal["cash", "sac", "price"] = args.system
        down_pct = Decimal("100") if system == "cash" else args.down_payment_pct
        term_months = 0 if system == "cash" else 360
        uw_input = RealEstateUnderwritingInput(
            purchase_price_brl=args.price,
            down_payment_pct=down_pct,
            amortization_system=system,
            loan_term_months=term_months,
            interest_rate_annual_pct=args.rate_pct,
            monthly_gross_rent_brl=args.rent,
            holding_period_years=args.years,
            expected_ipca_annual_pct=args.ipca_pct,
            expected_appreciation_annual_pct=args.ipca_pct,
            rent_growth_annual_pct=args.ipca_pct,
            tesouro_ipca_real_rate_pct=args.tesouro_real_pct,
            selic_cdi_annual_pct=args.selic_pct,
            fii_benchmarks=[
                FiiBenchmarkInput(
                    ticker=args.fii_ticker,
                    monthly_recurring_yield_pct=args.fii_monthly_yield_pct,
                    expected_price_appreciation_annual_pct=args.ipca_pct,
                    yield_source="manual_recurring",
                )
            ],
        )

    raw_out = engine.underwrite_br_real_estate_json(uw_input.model_dump_json())
    result = RealEstateUnderwritingResult.model_validate_json(raw_out)
    if args.json:
        sys.stdout.write(f"{result.model_dump_json(indent=2)}\n")
    else:
        _render_rich_summary(result, Console())
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
