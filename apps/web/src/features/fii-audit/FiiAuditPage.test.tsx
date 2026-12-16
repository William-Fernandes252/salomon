import { fireEvent, render, screen } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import type { CitationAnchor, FIIMonthlyAuditRecord, GroundedMetric } from "./api";
import { DreBreakdownTable } from "./DreBreakdownTable";
import { YieldScorecard } from "./YieldScorecard";

function makeMetric(
  metricName: string,
  value: string | null,
  unit: string,
  citations: CitationAnchor[] = [],
): GroundedMetric {
  return {
    metric_name: metricName,
    value,
    unit,
    currency: unit === "BRL" ? "BRL" : null,
    period: "2026-10",
    status: value === null ? "not_found" : "verified",
    citations,
  };
}

function makeRecord(
  status: FIIMonthlyAuditRecord["verification"]["yield_verification_status"],
  coverage: string,
): FIIMonthlyAuditRecord {
  const sha = "a".repeat(64);
  const anchor: CitationAnchor = {
    document_sha256: sha,
    visibility: "workspace_private",
    file_name: "hglg11-2026-10.pdf",
    page_number: 3,
    cited_text: "Receita de Locacao: R$ 1.000.000,00 no mes.",
    bbox_coords: [0.1, 0.2, 0.8, 0.25],
    bbox_precision: "exact_block",
  };

  return {
    audit_id: "audit-1",
    workspace_id: "00000000-0000-0000-0000-000000000001",
    extraction_id: "ext-1",
    document_sha256: sha,
    file_name: "hglg11-2026-10.pdf",
    page_count: 12,
    parser_name: "pdfplumber",
    extraction_cache_hit: true,
    created_at: "2026-12-15T12:00:00Z",
    extracted_report: {
      ticker: "HGLG11",
      fund_name: "CSHG Logística FII",
      segment: "tijolo",
      reference_month: "2026-10",
      shares_outstanding: makeMetric("shares_outstanding", "1000000", "shares"),
      recurring_revenues_brl: makeMetric("recurring_revenues_brl", "1000000.00", "BRL", [anchor]),
      recurring_expenses_brl: makeMetric("recurring_expenses_brl", "120000.00", "BRL"),
      non_recurring_net_result_brl: makeMetric("non_recurring_net_result_brl", "170000.00", "BRL"),
      performance_fee_brl: makeMetric("performance_fee_brl", "0.00", "BRL"),
      reserve_movement_brl: makeMetric("reserve_movement_brl", "50000.00", "BRL"),
      reported_total_net_result_brl: makeMetric(
        "reported_total_net_result_brl",
        "1050000.00",
        "BRL",
      ),
      reported_total_net_result_per_share_brl: makeMetric(
        "reported_total_net_result_per_share_brl",
        "1.05",
        "BRL",
      ),
      headline_distribution_total_brl: makeMetric(
        "headline_distribution_total_brl",
        "1100000.00",
        "BRL",
      ),
      headline_distribution_per_share_brl: makeMetric(
        "headline_distribution_per_share_brl",
        "1.10",
        "BRL",
      ),
      closing_share_price_brl: makeMetric("closing_share_price_brl", "158.00", "BRL"),
      nav_per_share_brl: makeMetric("nav_per_share_brl", "160.00", "BRL"),
      reported_monthly_headline_yield_pct: makeMetric(
        "reported_monthly_headline_yield_pct",
        "0.70",
        "pct",
      ),
      reported_annualized_headline_yield_pct: makeMetric(
        "reported_annualized_headline_yield_pct",
        "8.40",
        "pct",
      ),
      reported_monthly_recurring_yield_pct: makeMetric(
        "reported_monthly_recurring_yield_pct",
        null,
        "pct",
      ),
      reported_annualized_recurring_yield_pct: makeMetric(
        "reported_annualized_recurring_yield_pct",
        null,
        "pct",
      ),
      physical_vacancy_pct: makeMetric("physical_vacancy_pct", "4.50", "pct"),
      financial_vacancy_pct: makeMetric("financial_vacancy_pct", "4.10", "pct"),
      line_item_notes: [],
    },
    verification: {
      price_source: "report_closing_price",
      effective_share_price_brl: "158.00",
      recurring_result_brl: "880000.00",
      computed_total_net_result_brl: "1050000.00",
      recurring_result_per_share_brl: "0.8800",
      non_recurring_result_per_share_brl: "0.1700",
      reserve_movement_per_share_brl: "0.0500",
      computed_total_net_result_per_share_brl: "1.0500",
      implied_distribution_per_share_brl: "1.1000",
      net_result_per_share_delta_brl: "0.0000",
      distribution_per_share_delta_brl: "0.0000",
      distribution_coverage_ratio: coverage,
      p_vp_ratio: "0.9875",
      monthly_recurring_yield_pct: "0.5570",
      simple_annualized_recurring_yield_pct: "6.6840",
      compound_annualized_recurring_yield_pct: "6.8920",
      monthly_headline_yield_pct: "0.6962",
      simple_annualized_headline_yield_pct: "8.3544",
      compound_annualized_headline_yield_pct: "8.6833",
      non_recurring_yield_spread_pct: "0.1392",
      dre_arithmetic_status: "reconciled",
      yield_verification_status: status,
      annualized_recurring_match: "not_reported",
      annualized_headline_match: "simple_12x",
      calculation_hash: "b".repeat(64),
    },
  };
}

describe("FII Audit UI", () => {
  it("renders subsidized distribution and verified sustainable states and submits recalculate", () => {
    const onRecalculate = vi.fn();
    const { rerender } = render(
      <YieldScorecard
        record={makeRecord("subsidized_distribution", "0.8000")}
        onRecalculate={onRecalculate}
      />,
    );

    expect(screen.getByText("Subsidized Distribution")).toBeInTheDocument();
    expect(screen.getByText("0.80x")).toBeInTheDocument();
    expect(screen.getByText("Cached Extraction ($0 LLM)")).toBeInTheDocument();

    const priceInput = screen.getByLabelText("Override Share Price (BRL)");
    fireEvent.change(priceInput, { target: { value: "145.00" } });
    fireEvent.click(screen.getByRole("button", { name: "Recalculate in Rust" }));
    expect(onRecalculate).toHaveBeenCalledWith("145.00");

    rerender(
      <YieldScorecard
        record={makeRecord("verified_sustainable", "1.0500")}
        onRecalculate={onRecalculate}
      />,
    );
    expect(screen.getByText("Verified Sustainable")).toBeInTheDocument();
    expect(screen.getByText("1.05x")).toBeInTheDocument();
  });

  it("selects citation anchor when clicking a DRE row citation button", () => {
    const record = makeRecord("subsidized_distribution", "0.8000");
    const onSelectAnchor = vi.fn();
    const firstAnchor = record.extracted_report.recurring_revenues_brl.citations?.[0] ?? null;

    render(
      <DreBreakdownTable
        record={record}
        selectedAnchor={firstAnchor}
        onSelectAnchor={onSelectAnchor}
      />,
    );

    const citationButton = screen.getByRole("button", { name: "p.3 · Exact" });
    fireEvent.click(citationButton);
    expect(onSelectAnchor).toHaveBeenCalledWith(firstAnchor);
    expect(screen.getByText(/Receita de Locacao: R\$ 1\.000\.000,00/)).toBeInTheDocument();
  });

  it("renders the missing share price state with empty yields and the new recurring-deficit state", () => {
    const missingPrice = makeRecord("unverifiable_missing_price", "1.0500");
    missingPrice.verification.effective_share_price_brl = null;
    missingPrice.verification.price_source = "missing";
    missingPrice.verification.monthly_recurring_yield_pct = null;
    missingPrice.verification.simple_annualized_recurring_yield_pct = null;
    missingPrice.verification.compound_annualized_recurring_yield_pct = null;
    missingPrice.verification.p_vp_ratio = null;

    const { rerender } = render(<YieldScorecard record={missingPrice} onRecalculate={vi.fn()} />);
    expect(screen.getByText("Missing Share Price")).toBeInTheDocument();

    rerender(
      <YieldScorecard
        record={makeRecord("negative_recurring_result", "0.0000")}
        onRecalculate={vi.fn()}
      />,
    );
    expect(screen.getByText("Negative Recurring Result")).toBeInTheDocument();
  });

  it("lists every grounded metric extracted from the report", () => {
    render(
      <DreBreakdownTable
        record={makeRecord("verified_sustainable", "1.0500")}
        selectedAnchor={null}
        onSelectAnchor={vi.fn()}
      />,
    );

    for (const label of [
      "Reported Total Net Result / Share",
      "Headline Distribution (Total)",
      "Reported Annualized Headline Yield",
      "Reported Annualized Recurring Yield",
    ]) {
      expect(screen.getByText(label)).toBeInTheDocument();
    }
  });
});
