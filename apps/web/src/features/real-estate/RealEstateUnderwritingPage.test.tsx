import { render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import type { RealEstateUnderwritingResult } from "./api";
import { RealEstateUnderwritingPage } from "./RealEstateUnderwritingPage";

const MOCK_RESULT: RealEstateUnderwritingResult = {
  initial_equity_outlay_brl: "295000.00",
  itbi_brl: "30000.00",
  notary_registry_brl: "15000.00",
  initial_loan_principal_brl: "800000.00",
  adjusted_cost_basis_brl: "1095000.00",
  gross_exit_price_brl: "1552969.42",
  selling_brokerage_brl: "93178.17",
  exit_capital_gains_tax_brl: "54718.69",
  remaining_loan_balance_at_exit_brl: "533333.33",
  cash_sweep_after_tax_brl: "0.00",
  ipca_deflator_at_exit: "1.55296942",
  calculation_hash: "a".repeat(64),
  property_leg: {
    leg_id: "physical_property",
    label: "Physical Real Estate (SAC)",
    asset_class: "DIRECT_BR_REAL_ESTATE",
    yield_source: null,
    source_audit_id: null,
    initial_equity_outlay_brl: "295000.00",
    total_out_of_pocket_brl: "450000.00",
    peak_cumulative_outlay_brl: "745000.00",
    gross_terminal_wealth_brl: "1019636.09",
    liquidation_tax_brl: "147896.86",
    nominal_terminal_net_wealth_brl: "871739.23",
    real_terminal_net_wealth_brl: "561337.04",
    irr_status: "converged",
    nominal_net_irr_pct: "2.3500",
    real_net_irr_pct: "-2.0574",
    standalone_nominal_net_irr_pct: "2.3500",
    standalone_real_net_irr_pct: "-2.0574",
    real_spread_vs_tesouro_pct: "-8.2000",
  },
  tesouro_leg: {
    leg_id: "tesouro_ipca",
    label: "Tesouro IPCA+ Principal",
    asset_class: "BR_FIXED_INCOME",
    yield_source: null,
    source_audit_id: null,
    initial_equity_outlay_brl: "295000.00",
    total_out_of_pocket_brl: "450000.00",
    peak_cumulative_outlay_brl: "745000.00",
    gross_terminal_wealth_brl: "1600000.00",
    liquidation_tax_brl: "140000.00",
    nominal_terminal_net_wealth_brl: "1460000.00",
    real_terminal_net_wealth_brl: "940134.42",
    irr_status: "converged",
    nominal_net_irr_pct: "10.9200",
    real_net_irr_pct: "6.1426",
    standalone_nominal_net_irr_pct: null,
    standalone_real_net_irr_pct: null,
    real_spread_vs_tesouro_pct: "0.0000",
  },
  fii_legs: [
    {
      leg_id: "fii_hglg11",
      label: "HGLG11",
      asset_class: "BR_FII",
      yield_source: "verified_audit_recurring",
      source_audit_id: "audit-1",
      initial_equity_outlay_brl: "295000.00",
      total_out_of_pocket_brl: "450000.00",
      peak_cumulative_outlay_brl: "745000.00",
      gross_terminal_wealth_brl: "1850000.00",
      liquidation_tax_brl: "75000.00",
      nominal_terminal_net_wealth_brl: "1775000.00",
      real_terminal_net_wealth_brl: "1142971.65",
      irr_status: "converged",
      nominal_net_irr_pct: "13.1000",
      real_net_irr_pct: "8.2297",
      standalone_nominal_net_irr_pct: null,
      standalone_real_net_irr_pct: null,
      real_spread_vs_tesouro_pct: "2.0871",
    },
  ],
  annual_schedule: [
    {
      year: 1,
      gross_rent_brl: "72000.00",
      operating_costs_and_tax_brl: "24000.00",
      debt_service_interest_brl: "82000.00",
      debt_service_amortization_brl: "26666.67",
      debt_service_fees_brl: "1200.00",
      net_cash_flow_brl: "-61866.67",
      out_of_pocket_contribution_brl: "61866.67",
      ending_loan_balance_brl: "773333.33",
      estimated_property_value_brl: "1254000.00",
    },
  ],
  alternate_amortization: {
    amortization_system: "price",
    first_installment_brl: "7150.00",
    last_installment_brl: "7150.00",
    total_interest_paid_brl: "790000.00",
    total_out_of_pocket_brl: "410000.00",
    real_terminal_net_wealth_brl: "540000.00",
    irr_status: "converged",
    nominal_net_irr_pct: "2.1000",
    real_net_irr_pct: "-2.2967",
    real_spread_vs_tesouro_pct: "-8.4393",
  },
  fipezap_comparison: {
    area_sqm: "90",
    property_price_per_sqm_brl: "13333.33",
    property_rent_per_sqm_brl: "66.67",
    property_gross_yield_pct: "6.0000",
    fipezap_avg_sale_price_m2_brl: "11200.00",
    fipezap_avg_rent_price_m2_brl: "56.00",
    fipezap_gross_yield_pct: "6.00",
    sale_price_vs_fipezap_pct: "19.05",
    rent_vs_fipezap_pct: "19.05",
    gross_yield_vs_fipezap_pp: "0.0000",
  },
  sensitivity_grid: {
    x_axis: "vacancy_pct",
    y_axis: "appreciation_annual_pct",
    x_values: ["4.00", "8.00"],
    y_values: ["2.00", "4.50"],
    cells: [
      {
        x_value: "4.00",
        y_value: "2.00",
        irr_status: "converged",
        real_net_irr_pct: "-4.00",
        real_spread_vs_tesouro_pct: "-10.00",
        real_terminal_net_wealth_brl: "420000.00",
      },
      {
        x_value: "8.00",
        y_value: "2.00",
        irr_status: "converged",
        real_net_irr_pct: "-4.50",
        real_spread_vs_tesouro_pct: "-10.50",
        real_terminal_net_wealth_brl: "390000.00",
      },
      {
        x_value: "4.00",
        y_value: "4.50",
        irr_status: "converged",
        real_net_irr_pct: "-1.50",
        real_spread_vs_tesouro_pct: "-7.64",
        real_terminal_net_wealth_brl: "580000.00",
      },
      {
        x_value: "8.00",
        y_value: "4.50",
        irr_status: "converged",
        real_net_irr_pct: "-2.05",
        real_spread_vs_tesouro_pct: "-8.20",
        real_terminal_net_wealth_brl: "561337.04",
      },
    ],
  },
};

describe("RealEstateUnderwritingPage", () => {
  it("renders opportunity-cost matrix, FipeZAP sanity check, schedule, and sensitivity grid", () => {
    render(<RealEstateUnderwritingPage initialPreview={MOCK_RESULT} />);

    expect(screen.getByText("Opportunity-Cost Comparison")).toBeInTheDocument();
    expect(screen.getByText("Physical Real Estate (SAC)")).toBeInTheDocument();
    expect(screen.getByText("Tesouro IPCA+ Principal")).toBeInTheDocument();
    expect(screen.getByText("HGLG11")).toBeInTheDocument();
    expect(screen.getByText("verified_audit_recurring")).toBeInTheDocument();
    expect(screen.getByText(/FipeZAP Sanity Check/)).toBeInTheDocument();
    expect(screen.getByText(/Switch SAC → PRICE/)).toBeInTheDocument();
    expect(screen.getByText("2D Sensitivity Stress Test")).toBeInTheDocument();
  });
});
