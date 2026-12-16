import { useEffect, useState } from "react";
import type { FIIMonthlyAuditRecord, FIIYieldVerification } from "./api";

interface YieldScorecardProps {
  record: FIIMonthlyAuditRecord;
  onRecalculate: (newPriceBrl: string | null) => Promise<void> | void;
  isRecalculating?: boolean;
}

type StatusSlug = FIIYieldVerification["yield_verification_status"];

const STATUS_BADGE: Record<StatusSlug, { label: string; className: string }> = {
  verified_sustainable: {
    label: "Verified Sustainable",
    className: "border-emerald-500/40 bg-emerald-500/15 text-emerald-300",
  },
  subsidized_distribution: {
    label: "Subsidized Distribution",
    className: "border-amber-500/40 bg-amber-500/15 text-amber-300",
  },
  negative_recurring_result: {
    label: "Negative Recurring Result",
    className: "border-rose-500/40 bg-rose-500/15 text-rose-300",
  },
  reported_yield_discrepancy: {
    label: "Yield Discrepancy",
    className: "border-rose-500/40 bg-rose-500/15 text-rose-300",
  },
  unverifiable_missing_price: {
    label: "Missing Share Price",
    className: "border-slate-500/40 bg-slate-500/15 text-slate-300",
  },
  dre_mismatch: {
    label: "DRE Mismatch",
    className: "border-rose-500/40 bg-rose-500/15 text-rose-300",
  },
};

function formatPct(value: string | null | undefined): string {
  if (value === null || value === undefined) {
    return "—";
  }
  const num = Number(value);
  return Number.isFinite(num) ? `${num.toFixed(2)}%` : `${value}%`;
}

function formatRatio(value: string | null | undefined, suffix = "x"): string {
  if (value === null || value === undefined) {
    return "—";
  }
  const num = Number(value);
  return Number.isFinite(num) ? `${num.toFixed(2)}${suffix}` : value;
}

function formatBrl(value: string | null | undefined): string {
  if (value === null || value === undefined) {
    return "—";
  }
  const num = Number(value);
  return Number.isFinite(num) ? `R$ ${num.toFixed(2)}` : `R$ ${value}`;
}

export function YieldScorecard({
  record,
  onRecalculate,
  isRecalculating = false,
}: YieldScorecardProps) {
  const { extracted_report: report, verification } = record;
  const badge = STATUS_BADGE[verification.yield_verification_status];
  const [priceInput, setPriceInput] = useState(verification.effective_share_price_brl ?? "");

  useEffect(() => {
    setPriceInput(verification.effective_share_price_brl ?? "");
  }, [verification.effective_share_price_brl]);

  async function handleSubmit(event: React.FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const trimmed = priceInput.trim();
    await onRecalculate(trimmed.length > 0 ? trimmed : null);
  }

  return (
    <section className="rounded-xl border border-slate-800 bg-slate-900/80 p-5">
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div>
          <div className="flex flex-wrap items-center gap-2">
            <h2 className="font-mono text-xl font-semibold text-white">{report.ticker}</h2>
            <span className="rounded-full border border-slate-700 bg-slate-800 px-2.5 py-0.5 text-xs uppercase tracking-wide text-slate-300">
              {report.segment}
            </span>
            <span className="rounded-full border border-slate-700 bg-slate-800 px-2.5 py-0.5 font-mono text-xs text-slate-300">
              {report.reference_month}
            </span>
            <span className="rounded-full border border-slate-700 bg-slate-800 px-2.5 py-0.5 text-xs text-slate-400">
              {record.parser_name}
            </span>
            {record.extraction_cache_hit ? (
              <span className="rounded-full border border-sky-500/40 bg-sky-500/10 px-2.5 py-0.5 text-xs text-sky-300">
                Cached Extraction ($0 LLM)
              </span>
            ) : null}
          </div>
          <p className="mt-1 text-sm text-slate-300">{report.fund_name}</p>
        </div>

        <div className="flex flex-col items-end gap-1">
          <span
            className={`rounded-full border px-3 py-1 text-xs font-semibold ${badge.className}`}
          >
            {badge.label}
          </span>
          <span className="text-xs text-slate-400">
            DRE:{" "}
            <strong className="font-mono text-slate-200">
              {verification.dre_arithmetic_status}
            </strong>
          </span>
        </div>
      </div>

      <div className="mt-5 grid grid-cols-1 gap-4 md:grid-cols-2">
        <div className="rounded-lg border border-emerald-500/20 bg-slate-950/60 p-4">
          <p className="text-xs font-semibold uppercase tracking-wider text-emerald-400">
            Recurring Yield (Rust Verified)
          </p>
          <p className="mt-2 font-mono text-2xl font-semibold text-white">
            {formatPct(verification.monthly_recurring_yield_pct)}{" "}
            <span className="text-xs font-normal text-slate-400">/ month</span>
          </p>
          <dl className="mt-3 grid grid-cols-2 gap-2 text-xs text-slate-300">
            <div>
              <dt className="text-slate-400">12x Simple</dt>
              <dd className="font-mono text-slate-100">
                {formatPct(verification.simple_annualized_recurring_yield_pct)}
              </dd>
            </div>
            <div>
              <dt className="text-slate-400">Compound</dt>
              <dd className="font-mono text-slate-100">
                {formatPct(verification.compound_annualized_recurring_yield_pct)}
              </dd>
            </div>
          </dl>
        </div>

        <div className="rounded-lg border border-slate-800 bg-slate-950/60 p-4">
          <p className="text-xs font-semibold uppercase tracking-wider text-slate-400">
            Headline Distribution Yield
          </p>
          <p className="mt-2 font-mono text-2xl font-semibold text-white">
            {formatPct(verification.monthly_headline_yield_pct)}{" "}
            <span className="text-xs font-normal text-slate-400">/ month</span>
          </p>
          <dl className="mt-3 grid grid-cols-2 gap-2 text-xs text-slate-300">
            <div>
              <dt className="text-slate-400">12x Simple</dt>
              <dd className="font-mono text-slate-100">
                {formatPct(verification.simple_annualized_headline_yield_pct)}
              </dd>
            </div>
            <div>
              <dt className="text-slate-400">Compound</dt>
              <dd className="font-mono text-slate-100">
                {formatPct(verification.compound_annualized_headline_yield_pct)}
              </dd>
            </div>
          </dl>
        </div>
      </div>

      <dl className="mt-4 grid grid-cols-2 gap-4 rounded-lg border border-slate-800/80 bg-slate-950/40 p-3 text-xs sm:grid-cols-4">
        <div>
          <dt className="text-slate-400">Distribution Coverage</dt>
          <dd className="mt-1 font-mono text-sm font-semibold text-slate-100">
            {formatRatio(verification.distribution_coverage_ratio, "x")}
          </dd>
        </div>
        <div>
          <dt className="text-slate-400">P / VP Ratio</dt>
          <dd className="mt-1 font-mono text-sm font-semibold text-slate-100">
            {formatRatio(verification.p_vp_ratio, "x")}
          </dd>
        </div>
        <div>
          <dt className="text-slate-400">Effective Price ({verification.price_source})</dt>
          <dd className="mt-1 font-mono text-sm text-slate-100">
            {formatBrl(verification.effective_share_price_brl)}
          </dd>
        </div>
        <div>
          <dt className="text-slate-400">Non-Recurring Spread</dt>
          <dd className="mt-1 font-mono text-sm text-slate-100">
            {formatPct(verification.non_recurring_yield_spread_pct)}
          </dd>
        </div>
      </dl>

      <form
        onSubmit={handleSubmit}
        className="mt-4 flex flex-wrap items-end justify-between gap-3 border-t border-slate-800 pt-4"
      >
        <div className="flex flex-wrap items-end gap-3">
          <div>
            <label
              htmlFor={`override-price-${record.audit_id}`}
              className="block text-xs font-medium text-slate-300"
            >
              Override Share Price (BRL)
            </label>
            <input
              id={`override-price-${record.audit_id}`}
              type="text"
              inputMode="decimal"
              placeholder="e.g. 152.50"
              value={priceInput}
              onChange={(event) => setPriceInput(event.target.value)}
              className="mt-1 w-40 rounded-md border border-slate-700 bg-slate-950 px-3 py-1.5 font-mono text-sm text-white placeholder:text-slate-500 focus:border-emerald-500 focus:outline-none"
            />
          </div>
          <button
            type="submit"
            disabled={isRecalculating}
            className="rounded-md bg-emerald-600 px-3.5 py-1.5 text-sm font-medium text-white transition hover:bg-emerald-500 disabled:cursor-not-allowed disabled:opacity-50"
          >
            {isRecalculating ? "Recalculating..." : "Recalculate in Rust"}
          </button>
        </div>

        <p className="font-mono text-[11px] text-slate-500" title={verification.calculation_hash}>
          Hash: {verification.calculation_hash.slice(0, 12)}...
        </p>
      </form>
    </section>
  );
}
