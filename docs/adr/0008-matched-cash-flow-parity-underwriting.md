---
status: accepted
---

# Matched Cash-Flow Parity for Real Estate Opportunity-Cost Comparisons

Every Real Estate Underwriting compares a direct Brazilian real estate acquisition against liquid Brazilian FIIs and maturity-matched Tesouro IPCA+ Principal (NTN-B Principal) using **Matched Cash-Flow Parity**: at `t = 0`, every liquid benchmark invests the exact upfront equity outlay of the property (down payment + ITBI + notary/registry + initial capex); in every month `t = 1..N`, whenever the property requires an out-of-pocket cash injection (mortgage + operating costs + taxes > gross rent), each liquid benchmark receives that exact same monthly contribution; positive monthly property surpluses sweep into an after-tax CDI/Selic cash reserve, FII recurring distributions reinvest into FII shares, and Tesouro IPCA+ applies Brazil's regressive fixed-income IR table per monthly contribution tranche at liquidation (`t = N`). Alongside Real Terminal Net Wealth and matched-parity Nominal/Real Net IRR (computed in pure `rust_decimal` via exact Fisher deflation), Salomon also reports Standalone Unreinvested Property Net IRR so the cash-sweep rate never obscures the property's intrinsic return.

## Considered Options

- **Standalone IRR-to-IRR comparison**: Simpler to implement without simulating monthly contributions into liquid benchmarks, but hides the wealth impact of recurring negative-carry mortgage top-ups and misleads when comparing leveraged real estate against unleveraged liquid assets.
- **Unleveraged (100% cash) comparisons only**: Avoids asymmetric monthly cash flows, but omits the primary economic mechanism (SFH/SFI SAC and PRICE leverage) used in Brazilian direct real estate underwriting.
- **Flat 15% IR on the entire Tesouro IPCA+ balance**: Simpler than per-tranche tracking, but systematically overstates after-tax benchmark wealth when monthly top-up contributions occur within 720 days of liquidation.

## Consequences

- `crates/salomon-engine` maintains monthly cash-flow timelines and per-tranche cost basis / holding durations for Tesouro IPCA+ and FIIs in base-10 `rust_decimal` without binary floating-point arithmetic.
- Underwater leveraged scenarios (`terminal_net_equity <= 0`) emit explicit `irr_status` (`negative_terminal_equity` / `no_real_root`) with nullable IRR fields while always reporting exact terminal net wealth and cumulative out-of-pocket outlays.
- Future investor tax profiles (`PJ / Holding Patrimonial`) and multi-currency benchmarks (USD / US Treasuries) extend the same cash-flow parity ledger rather than introducing a parallel comparison model.
