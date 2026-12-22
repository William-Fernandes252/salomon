import type { RealEstateUnderwritingResult } from "./api";

interface CashFlowSchedulePanelProps {
  result: RealEstateUnderwritingResult;
  currentSystem: "cash" | "sac" | "price";
  onSwitchSystem: (system: "sac" | "price") => void;
}

function formatBrl(raw: string | number | null | undefined): string {
  if (raw === null || raw === undefined) {
    return "—";
  }
  const num = Number(raw);
  if (!Number.isFinite(num)) {
    return String(raw);
  }
  return num.toLocaleString("pt-BR", {
    style: "currency",
    currency: "BRL",
    maximumFractionDigits: 0,
  });
}

export function CashFlowSchedulePanel({
  result,
  currentSystem,
  onSwitchSystem,
}: CashFlowSchedulePanelProps) {
  const alt = result.alternate_amortization;

  return (
    <section className="space-y-4 rounded-xl border border-slate-800 bg-slate-900/60 p-5">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h3 className="text-base font-semibold text-white">
            Annual Cash-Flow &amp; Amortization Schedule
          </h3>
          <p className="text-xs text-slate-400">
            Yearly rollup of gross rent, operating costs &amp; PF tax, debt service, and loan
            balance.
          </p>
        </div>

        {alt && (alt.amortization_system === "sac" || alt.amortization_system === "price") && (
          <div className="flex flex-wrap items-center gap-3 rounded-lg border border-slate-700 bg-slate-950/70 px-3 py-2 text-xs">
            <span className="text-slate-300">
              Alt <strong className="uppercase">{alt.amortization_system}</strong>: 1st{" "}
              <span className="font-mono text-white">{formatBrl(alt.first_installment_brl)}</span>,
              Interest{" "}
              <span className="font-mono text-white">{formatBrl(alt.total_interest_paid_brl)}</span>
              , Real Spread{" "}
              <span className="font-mono text-emerald-300">
                {alt.real_spread_vs_tesouro_pct !== null &&
                alt.real_spread_vs_tesouro_pct !== undefined
                  ? `${Number(alt.real_spread_vs_tesouro_pct).toFixed(2)} pp`
                  : "—"}
              </span>
            </span>
            <button
              type="button"
              onClick={() => onSwitchSystem(alt.amortization_system as "sac" | "price")}
              className="rounded border border-emerald-500/50 bg-emerald-500/10 px-2.5 py-1 text-xs font-medium text-emerald-300 hover:bg-emerald-500/20"
            >
              Switch {currentSystem.toUpperCase()} → {alt.amortization_system.toUpperCase()}
            </button>
          </div>
        )}
      </div>

      <div className="overflow-x-auto">
        <table className="w-full text-left text-xs">
          <thead className="border-b border-slate-800 text-[11px] uppercase tracking-wider text-slate-400">
            <tr>
              <th className="py-2 pr-2">Year</th>
              <th className="px-2 py-2 text-right">Gross Rent</th>
              <th className="px-2 py-2 text-right">Opex + PF Tax</th>
              <th className="px-2 py-2 text-right">Interest</th>
              <th className="px-2 py-2 text-right">Amort.</th>
              <th className="px-2 py-2 text-right">Net Cash Flow</th>
              <th className="px-2 py-2 text-right">Top-Up</th>
              <th className="px-2 py-2 text-right">Loan Balance</th>
              <th className="py-2 pl-2 text-right">Property Value</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-slate-800/80 font-mono text-slate-100">
            {result.annual_schedule.map((row) => (
              <tr key={row.year} className="hover:bg-slate-800/30">
                <td className="py-2 pr-2 font-sans text-slate-300">Y{row.year}</td>
                <td className="px-2 py-2 text-right">{formatBrl(row.gross_rent_brl)}</td>
                <td className="px-2 py-2 text-right text-slate-300">
                  {formatBrl(row.operating_costs_and_tax_brl)}
                </td>
                <td className="px-2 py-2 text-right text-slate-300">
                  {formatBrl(row.debt_service_interest_brl)}
                </td>
                <td className="px-2 py-2 text-right text-slate-300">
                  {formatBrl(row.debt_service_amortization_brl)}
                </td>
                <td
                  className={`px-2 py-2 text-right ${
                    Number(row.net_cash_flow_brl) < 0 ? "text-rose-300" : "text-emerald-300"
                  }`}
                >
                  {formatBrl(row.net_cash_flow_brl)}
                </td>
                <td className="px-2 py-2 text-right text-amber-200">
                  {formatBrl(row.out_of_pocket_contribution_brl)}
                </td>
                <td className="px-2 py-2 text-right text-slate-300">
                  {formatBrl(row.ending_loan_balance_brl)}
                </td>
                <td className="py-2 pl-2 text-right">
                  {formatBrl(row.estimated_property_value_brl)}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </section>
  );
}
