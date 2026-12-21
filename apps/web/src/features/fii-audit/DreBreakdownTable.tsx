import type { CitationAnchor, FIIMonthlyAuditRecord, GroundedMetric } from "./api";

interface DreBreakdownTableProps {
  record: FIIMonthlyAuditRecord;
  selectedAnchor: CitationAnchor | null;
  onSelectAnchor: (anchor: CitationAnchor) => void;
}

interface MetricRowConfig {
  key: string;
  label: string;
  metric: GroundedMetric;
}

function formatMetricValue(metric: GroundedMetric): string {
  if (metric.value === null || metric.value === undefined) {
    return "Not found";
  }
  if (metric.currency === "BRL") {
    const numeric = Number(metric.value);
    return Number.isFinite(numeric)
      ? `R$ ${numeric.toLocaleString("en-US", { minimumFractionDigits: 2, maximumFractionDigits: 4 })}`
      : `R$ ${metric.value}`;
  }
  if (metric.unit === "pct") {
    return `${metric.value}%`;
  }
  return metric.value;
}

const STATUS_PILL: Record<GroundedMetric["status"], string> = {
  verified: "bg-emerald-500/15 text-emerald-300 border-emerald-500/30",
  not_found: "bg-slate-700/40 text-slate-400 border-slate-600/40",
  ambiguous: "bg-amber-500/15 text-amber-300 border-amber-500/30",
};

export function DreBreakdownTable({
  record,
  selectedAnchor,
  onSelectAnchor,
}: DreBreakdownTableProps) {
  const { extracted_report: report, verification } = record;

  const rows: MetricRowConfig[] = [
    { key: "shares_outstanding", label: "Shares Outstanding", metric: report.shares_outstanding },
    {
      key: "recurring_revenues_brl",
      label: "Recurring Revenues",
      metric: report.recurring_revenues_brl,
    },
    {
      key: "recurring_expenses_brl",
      label: "Recurring Expenses",
      metric: report.recurring_expenses_brl,
    },
    {
      key: "non_recurring_net_result_brl",
      label: "Non-Recurring Net Result",
      metric: report.non_recurring_net_result_brl,
    },
    {
      key: "performance_fee_brl",
      label: "Performance Fee",
      metric: report.performance_fee_brl,
    },
    {
      key: "reserve_movement_brl",
      label: "Reserve Movement (+ drawdown / - retained)",
      metric: report.reserve_movement_brl,
    },
    {
      key: "reported_total_net_result_brl",
      label: "Reported Total Net Result",
      metric: report.reported_total_net_result_brl,
    },
    {
      key: "reported_total_net_result_per_share_brl",
      label: "Reported Total Net Result / Share",
      metric: report.reported_total_net_result_per_share_brl,
    },
    {
      key: "headline_distribution_total_brl",
      label: "Headline Distribution (Total)",
      metric: report.headline_distribution_total_brl,
    },
    {
      key: "headline_distribution_per_share_brl",
      label: "Headline Distribution / Share",
      metric: report.headline_distribution_per_share_brl,
    },
    {
      key: "closing_share_price_brl",
      label: "Report Closing Price",
      metric: report.closing_share_price_brl,
    },
    { key: "nav_per_share_brl", label: "NAV / Share (VP)", metric: report.nav_per_share_brl },
    {
      key: "reported_monthly_headline_yield_pct",
      label: "Reported Monthly Headline Yield",
      metric: report.reported_monthly_headline_yield_pct,
    },
    {
      key: "reported_annualized_headline_yield_pct",
      label: "Reported Annualized Headline Yield",
      metric: report.reported_annualized_headline_yield_pct,
    },
    {
      key: "reported_monthly_recurring_yield_pct",
      label: "Reported Monthly Recurring Yield",
      metric: report.reported_monthly_recurring_yield_pct,
    },
    {
      key: "reported_annualized_recurring_yield_pct",
      label: "Reported Annualized Recurring Yield",
      metric: report.reported_annualized_recurring_yield_pct,
    },
    {
      key: "physical_vacancy_pct",
      label: "Physical Vacancy",
      metric: report.physical_vacancy_pct,
    },
    {
      key: "financial_vacancy_pct",
      label: "Financial Vacancy",
      metric: report.financial_vacancy_pct,
    },
  ];

  return (
    <section className="rounded-xl border border-slate-800 bg-slate-900/80 p-5">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <h3 className="text-sm font-semibold uppercase tracking-wider text-slate-300">
          Cash-DRE & Grounded Metrics
        </h3>
        <div className="flex flex-wrap gap-3 font-mono text-xs text-slate-300">
          <span>Recurring/sh: R$ {verification.recurring_result_per_share_brl}</span>
          <span>Implied Dist/sh: R$ {verification.implied_distribution_per_share_brl}</span>
        </div>
      </div>

      <div className="mt-4 overflow-x-auto">
        <table className="w-full border-collapse text-left text-sm">
          <thead>
            <tr className="border-b border-slate-800 text-xs uppercase tracking-wider text-slate-400">
              <th className="py-2 pr-3 font-medium">Metric</th>
              <th className="py-2 pr-3 font-medium">Value</th>
              <th className="py-2 pr-3 font-medium">Status</th>
              <th className="py-2 font-medium">Citations</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-slate-800/70">
            {rows.map(({ key, label, metric }) => {
              const citations = metric.citations ?? [];
              return (
                <tr key={key} className="hover:bg-slate-800/30">
                  <td className="py-2.5 pr-3 text-slate-200">{label}</td>
                  <td className="py-2.5 pr-3 font-mono text-slate-100">
                    {formatMetricValue(metric)}
                  </td>
                  <td className="py-2.5 pr-3">
                    <span
                      className={`inline-block rounded-full border px-2 py-0.5 text-[11px] font-medium ${STATUS_PILL[metric.status]}`}
                    >
                      {metric.status}
                    </span>
                  </td>
                  <td className="py-2.5">
                    {citations.length === 0 ? (
                      <span className="text-xs text-slate-500">—</span>
                    ) : (
                      <div className="flex flex-wrap gap-1.5">
                        {citations.map((anchor) => {
                          const isSelected =
                            selectedAnchor?.page_number === anchor.page_number &&
                            selectedAnchor.cited_text === anchor.cited_text;
                          return (
                            <button
                              key={`${key}-${anchor.page_number}-${anchor.bbox_coords.join(",")}-${anchor.cited_text.slice(0, 24)}`}
                              type="button"
                              onClick={() => onSelectAnchor(anchor)}
                              className={`rounded border px-2 py-0.5 font-mono text-xs transition ${
                                isSelected
                                  ? "border-emerald-400 bg-emerald-500/20 text-emerald-200"
                                  : "border-slate-700 bg-slate-800/70 text-slate-300 hover:border-slate-500"
                              }`}
                            >
                              p.{anchor.page_number} ·{" "}
                              {anchor.bbox_precision === "exact_block" ? "Exact" : "Page"}
                            </button>
                          );
                        })}
                      </div>
                    )}
                  </td>
                </tr>
              );
            })}
          </tbody>
        </table>
      </div>

      {selectedAnchor ? (
        <div className="mt-4 rounded-lg border border-emerald-500/30 bg-slate-950/70 p-3">
          <p className="text-xs font-medium text-emerald-400">
            Selected Quote (Page {selectedAnchor.page_number} · {selectedAnchor.bbox_precision})
          </p>
          <blockquote className="mt-1 text-xs leading-relaxed text-slate-200">
            "{selectedAnchor.cited_text}"
          </blockquote>
        </div>
      ) : null}
    </section>
  );
}
