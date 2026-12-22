import type { OpportunityCostLegResult, RealEstateUnderwritingResult } from "./api";

interface OpportunityCostMatrixProps {
  result: RealEstateUnderwritingResult;
  warnings: string[];
}

function formatBrl(raw: string | number | null | undefined): string {
  if (raw === null || raw === undefined) {
    return "—";
  }
  const parsed = Number(raw);
  if (!Number.isFinite(parsed)) {
    return String(raw);
  }
  return parsed.toLocaleString("pt-BR", {
    style: "currency",
    currency: "BRL",
    maximumFractionDigits: 0,
  });
}

function formatPct(raw: string | number | null | undefined, suffix = "%"): string {
  if (raw === null || raw === undefined) {
    return "—";
  }
  const parsed = Number(raw);
  if (!Number.isFinite(parsed)) {
    return `${raw}${suffix}`;
  }
  return `${parsed.toFixed(2)}${suffix}`;
}

function yieldBadge(leg: OpportunityCostLegResult) {
  if (leg.yield_source === "verified_audit_recurring") {
    return (
      <span className="ml-2 rounded bg-emerald-500/20 px-1.5 py-0.5 text-[10px] font-medium text-emerald-300">
        verified_audit_recurring
      </span>
    );
  }
  if (leg.yield_source === "unverified_headline_yield") {
    return (
      <span className="ml-2 rounded bg-amber-500/20 px-1.5 py-0.5 text-[10px] font-medium text-amber-300">
        unverified_headline_yield
      </span>
    );
  }
  return null;
}

export function OpportunityCostMatrix({ result, warnings }: OpportunityCostMatrixProps) {
  const legs = [result.property_leg, result.tesouro_leg, ...result.fii_legs];
  const fz = result.fipezap_comparison;

  return (
    <section className="space-y-4 rounded-xl border border-slate-800 bg-slate-900/60 p-5">
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div>
          <h3 className="text-base font-semibold text-white">Opportunity-Cost Comparison</h3>
          <p className="text-xs text-slate-400">
            Matched Cash-Flow Parity in constant BRL (exact Fisher real deflation &amp; per-tranche
            regressive IR on Tesouro IPCA+).
          </p>
        </div>
        <span className="rounded border border-slate-700 bg-slate-950/70 px-2.5 py-1 font-mono text-[11px] text-slate-300">
          hash: {result.calculation_hash.slice(0, 12)}…
        </span>
      </div>

      {warnings.length > 0 && (
        <ul className="space-y-1 rounded-lg border border-amber-500/40 bg-amber-500/10 p-3 text-xs text-amber-200">
          {warnings.map((warning) => (
            <li key={warning}>{warning}</li>
          ))}
        </ul>
      )}

      <div className="overflow-x-auto">
        <table className="w-full text-left text-xs">
          <thead className="border-b border-slate-800 text-[11px] uppercase tracking-wider text-slate-400">
            <tr>
              <th className="py-2 pr-3">Asset Leg</th>
              <th className="px-2 py-2 text-right">Nominal IRR</th>
              <th className="px-2 py-2 text-right">Real IRR</th>
              <th className="px-2 py-2 text-right">Real Spread vs. IPCA+</th>
              <th className="px-2 py-2 text-right">Standalone Real IRR</th>
              <th className="px-2 py-2 text-right">Real Terminal Wealth</th>
              <th className="px-2 py-2 text-right">Total Top-Ups</th>
              <th className="px-2 py-2 text-right">Peak Outlay</th>
              <th className="py-2 pl-2 text-right">Exit Tax / Fees</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-slate-800/80 text-slate-100">
            {legs.map((leg) => {
              const spread =
                leg.real_spread_vs_tesouro_pct === null ||
                leg.real_spread_vs_tesouro_pct === undefined
                  ? null
                  : Number(leg.real_spread_vs_tesouro_pct);
              const spreadClass =
                spread === null
                  ? "text-slate-400"
                  : spread > 0
                    ? "text-emerald-300"
                    : spread < 0
                      ? "text-rose-300"
                      : "text-slate-300";

              return (
                <tr key={leg.leg_id} className="hover:bg-slate-800/30">
                  <td className="py-2.5 pr-3 font-medium">
                    {leg.label}
                    {yieldBadge(leg)}
                    {leg.irr_status !== "converged" && (
                      <span className="ml-2 rounded bg-rose-500/20 px-1.5 py-0.5 text-[10px] text-rose-300">
                        {leg.irr_status}
                      </span>
                    )}
                  </td>
                  <td className="px-2 py-2.5 text-right font-mono">
                    {formatPct(leg.nominal_net_irr_pct)}
                  </td>
                  <td className="px-2 py-2.5 text-right font-mono">
                    {formatPct(leg.real_net_irr_pct)}
                  </td>
                  <td className={`px-2 py-2.5 text-right font-mono font-semibold ${spreadClass}`}>
                    {formatPct(leg.real_spread_vs_tesouro_pct, " pp")}
                  </td>
                  <td className="px-2 py-2.5 text-right font-mono text-slate-300">
                    {formatPct(leg.standalone_real_net_irr_pct)}
                  </td>
                  <td className="px-2 py-2.5 text-right font-mono">
                    {formatBrl(leg.real_terminal_net_wealth_brl)}
                  </td>
                  <td className="px-2 py-2.5 text-right font-mono text-slate-300">
                    {formatBrl(leg.total_out_of_pocket_brl)}
                  </td>
                  <td className="px-2 py-2.5 text-right font-mono text-slate-300">
                    {formatBrl(leg.peak_cumulative_outlay_brl)}
                  </td>
                  <td className="py-2.5 pl-2 text-right font-mono text-slate-300">
                    {formatBrl(leg.liquidation_tax_brl)}
                  </td>
                </tr>
              );
            })}
          </tbody>
        </table>
      </div>

      <dl className="grid grid-cols-2 gap-3 rounded-lg border border-slate-800 bg-slate-950/60 p-3 text-xs sm:grid-cols-5">
        <div>
          <dt className="text-slate-400">Upfront Equity</dt>
          <dd className="mt-0.5 font-mono text-white">
            {formatBrl(result.initial_equity_outlay_brl)}
          </dd>
        </div>
        <div>
          <dt className="text-slate-400">ITBI + Notary</dt>
          <dd className="mt-0.5 font-mono text-white">
            {formatBrl(Number(result.itbi_brl) + Number(result.notary_registry_brl))}
          </dd>
        </div>
        <div>
          <dt className="text-slate-400">Exit GCAP Tax</dt>
          <dd className="mt-0.5 font-mono text-white">
            {formatBrl(result.exit_capital_gains_tax_brl)}
          </dd>
        </div>
        <div>
          <dt className="text-slate-400">Loan Balance @ Exit</dt>
          <dd className="mt-0.5 font-mono text-white">
            {formatBrl(result.remaining_loan_balance_at_exit_brl)}
          </dd>
        </div>
        <div>
          <dt className="text-slate-400">Cash Sweep (Net)</dt>
          <dd className="mt-0.5 font-mono text-emerald-300">
            {formatBrl(result.cash_sweep_after_tax_brl)}
          </dd>
        </div>
      </dl>

      {fz && (
        <div className="rounded-lg border border-slate-800 bg-slate-950/60 p-3">
          <p className="mb-2 text-[11px] font-semibold uppercase tracking-wider text-slate-400">
            FipeZAP Sanity Check ({fz.area_sqm} m²)
          </p>
          <dl className="grid grid-cols-1 gap-3 text-xs sm:grid-cols-3">
            <div>
              <dt className="text-slate-400">Sale Price / m²</dt>
              <dd className="mt-0.5 font-mono text-white">
                {formatBrl(fz.property_price_per_sqm_brl)}
                {fz.sale_price_vs_fipezap_pct !== null &&
                  fz.sale_price_vs_fipezap_pct !== undefined && (
                    <span className="ml-2 text-slate-400">
                      ({formatPct(fz.sale_price_vs_fipezap_pct)} vs. avg)
                    </span>
                  )}
              </dd>
            </div>
            <div>
              <dt className="text-slate-400">Gross Rent / m²</dt>
              <dd className="mt-0.5 font-mono text-white">
                {formatBrl(fz.property_rent_per_sqm_brl)}
                {fz.rent_vs_fipezap_pct !== null && fz.rent_vs_fipezap_pct !== undefined && (
                  <span className="ml-2 text-slate-400">
                    ({formatPct(fz.rent_vs_fipezap_pct)} vs. avg)
                  </span>
                )}
              </dd>
            </div>
            <div>
              <dt className="text-slate-400">Gross Rental Yield</dt>
              <dd className="mt-0.5 font-mono text-white">
                {formatPct(fz.property_gross_yield_pct)}
                {fz.gross_yield_vs_fipezap_pp !== null &&
                  fz.gross_yield_vs_fipezap_pp !== undefined && (
                    <span className="ml-2 text-slate-400">
                      ({formatPct(fz.gross_yield_vs_fipezap_pp, " pp")} vs. avg)
                    </span>
                  )}
              </dd>
            </div>
          </dl>
        </div>
      )}
    </section>
  );
}
