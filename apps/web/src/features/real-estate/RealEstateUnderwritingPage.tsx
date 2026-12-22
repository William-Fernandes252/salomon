import { useEffect, useState } from "react";
import { type FIIMonthlyAuditSummary, listFiiAudits } from "../fii-audit/api";
import {
  type BenchmarkProvenance,
  deleteUnderwriting,
  type FiiBenchmarkInput,
  type FipeZapSnapshot,
  fetchFiiQuote,
  fetchFipeZapBenchmarks,
  fetchMacroBenchmark,
  fetchTesouroIpcaCurve,
  getUnderwriting,
  listUnderwritings,
  previewUnderwriting,
  type RealEstateUnderwritingRequest,
  type RealEstateUnderwritingResult,
  type RealEstateUnderwritingSummary,
  saveUnderwriting,
} from "./api";
import { CashFlowSchedulePanel } from "./CashFlowSchedulePanel";
import { OpportunityCostMatrix } from "./OpportunityCostMatrix";
import { SensitivityGridPanel } from "./SensitivityGridPanel";

interface RealEstateUnderwritingPageProps {
  initialPreview?: RealEstateUnderwritingResult | null;
}

interface EditableFiiRow extends FiiBenchmarkInput {
  rowId: string;
}

const DEFAULT_FII: EditableFiiRow = {
  rowId: "default-hglg11",
  ticker: "HGLG11",
  monthly_recurring_yield_pct: "0.75",
  expected_price_appreciation_annual_pct: "4.5",
  yield_source: "manual_recurring",
};

function makeFiiRowId(): string {
  return typeof crypto !== "undefined" && "randomUUID" in crypto
    ? crypto.randomUUID()
    : `fii-${Date.now()}-${Math.random()}`;
}

export function RealEstateUnderwritingPage({
  initialPreview = null,
}: RealEstateUnderwritingPageProps) {
  const [name, setName] = useState("São Paulo 2BR Apartment");
  const [city, setCity] = useState("São Paulo");
  const [propertySegment, setPropertySegment] = useState<"residential" | "commercial">(
    "residential",
  );
  const [areaSqm, setAreaSqm] = useState("90");

  // Purchase & financing
  const [purchasePrice, setPurchasePrice] = useState("1200000");
  const [itbiPct, setItbiPct] = useState("3");
  const [notaryPct, setNotaryPct] = useState("1.5");
  const [initialCapex, setInitialCapex] = useState("40000");
  const [downPaymentPct, setDownPaymentPct] = useState("20");
  const [amortizationSystem, setAmortizationSystem] = useState<"cash" | "sac" | "price">("sac");
  const [loanTermMonths, setLoanTermMonths] = useState("360");
  const [interestRatePct, setInterestRatePct] = useState("10.5");
  const [loanIndexer, setLoanIndexer] = useState<"tr" | "ipca" | "fixed">("tr");
  const [trAnnualPct, setTrAnnualPct] = useState("1.0");
  const [loanFeesBrl, setLoanFeesBrl] = useState("100");

  // Operations & PF tax
  const [monthlyRent, setMonthlyRent] = useState("6000");
  const [rentGrowthPct, setRentGrowthPct] = useState("4.5");
  const [vacancyPct, setVacancyPct] = useState("8.33");
  const [managementPct, setManagementPct] = useState("8");
  const [maintenancePct, setMaintenancePct] = useState("5");
  const [iptuAnnual, setIptuAnnual] = useState("4800");
  const [condoMonthly, setCondoMonthly] = useState("1000");
  const [landlordYearRound, setLandlordYearRound] = useState(false);
  const [rentalTaxMode, setRentalTaxMode] = useState<
    "marginal_rate" | "standalone_progressive_table"
  >("marginal_rate");
  const [marginalTaxPct, setMarginalTaxPct] = useState("27.5");
  const [holdingYears, setHoldingYears] = useState("10");
  const [appreciationPct, setAppreciationPct] = useState("4.5");
  const [brokeragePct, setBrokeragePct] = useState("6");
  const [rolloverExempt, setRolloverExempt] = useState(false);

  // Macro & benchmarks
  const [ipcaPct, setIpcaPct] = useState("4.5");
  const [selicCdiPct, setSelicCdiPct] = useState("11.0");
  const [tesouroRealPct, setTesouroRealPct] = useState("6.5");
  const [b3CustodyPct, setB3CustodyPct] = useState("0.20");
  const [fiiList, setFiiList] = useState<EditableFiiRow[]>([DEFAULT_FII]);
  const [newFiiTicker, setNewFiiTicker] = useState("");
  const [fipezapData, setFipezapData] = useState<FipeZapSnapshot | null>(null);
  const [provenance, setProvenance] = useState<BenchmarkProvenance[]>([]);

  // Sensitivity axes
  const [xAxis, setXAxis] = useState<"vacancy_pct" | "interest_rate_annual_pct">("vacancy_pct");
  const [yAxis, setYAxis] = useState<"appreciation_annual_pct">("appreciation_annual_pct");

  // Server data & state
  const [previewResult, setPreviewResult] = useState<RealEstateUnderwritingResult | null>(
    initialPreview,
  );
  const [warnings, setWarnings] = useState<string[]>([]);
  const [savedList, setSavedList] = useState<RealEstateUnderwritingSummary[]>([]);
  const [fiiAudits, setFiiAudits] = useState<FIIMonthlyAuditSummary[]>([]);
  const [isLoading, setIsLoading] = useState(false);
  const [statusMessage, setStatusMessage] = useState<string | null>(null);
  const [errorMessage, setErrorMessage] = useState<string | null>(null);

  useEffect(() => {
    const controller = new AbortController();
    void listUnderwritings(controller.signal)
      .then((rows) => {
        if (!controller.signal.aborted) {
          setSavedList(rows);
        }
      })
      .catch(() => {
        // Ignore offline initial list failure.
      });
    void listFiiAudits(controller.signal)
      .then((rows) => {
        if (!controller.signal.aborted) {
          setFiiAudits(rows);
        }
      })
      .catch(() => {
        // Ignore offline initial list failure.
      });
    return () => controller.abort();
  }, []);

  function buildRequestPayload(
    overrides?: Partial<{
      amortizationSystem: "cash" | "sac" | "price";
      xAxis: "vacancy_pct" | "interest_rate_annual_pct";
      yAxis: "appreciation_annual_pct";
    }>,
  ): RealEstateUnderwritingRequest {
    const resolvedSystem = overrides?.amortizationSystem ?? amortizationSystem;
    const matchedFz = fipezapData?.items?.[0];
    const parsedArea = Number(areaSqm);

    return {
      name: name.trim() || "Untitled Property Underwriting",
      city: city.trim() || null,
      property_segment: propertySegment,
      benchmark_provenance: provenance,
      inputs: {
        purchase_price_brl: purchasePrice,
        itbi_pct: itbiPct,
        notary_registry_pct: notaryPct,
        initial_capex_brl: initialCapex,
        down_payment_pct: resolvedSystem === "cash" ? "100" : downPaymentPct,
        amortization_system: resolvedSystem,
        loan_term_months: resolvedSystem === "cash" ? 0 : Number(loanTermMonths),
        interest_rate_annual_pct: interestRatePct,
        loan_indexer: loanIndexer,
        tr_annual_pct: trAnnualPct,
        monthly_loan_insurance_and_admin_brl: loanFeesBrl,
        monthly_gross_rent_brl: monthlyRent,
        rent_growth_annual_pct: rentGrowthPct,
        vacancy_allowance_pct: vacancyPct,
        property_management_pct: managementPct,
        maintenance_reserve_pct: maintenancePct,
        property_tax_annual_brl: iptuAnnual,
        monthly_condo_fee_brl: condoMonthly,
        landlord_pays_iptu_condo_year_round: landlordYearRound,
        rental_tax_mode: rentalTaxMode,
        marginal_rental_tax_pct: marginalTaxPct,
        holding_period_years: Number(holdingYears),
        expected_appreciation_annual_pct: appreciationPct,
        selling_brokerage_pct: brokeragePct,
        apply_residential_rollover_exemption: rolloverExempt,
        expected_ipca_annual_pct: ipcaPct,
        selic_cdi_annual_pct: selicCdiPct,
        tesouro_ipca_real_rate_pct: tesouroRealPct,
        tesouro_b3_custody_fee_pct: b3CustodyPct,
        fii_benchmarks: fiiList.map(({ rowId: _rowId, ...rest }) => rest),
        fipezap_reference:
          matchedFz && Number.isFinite(parsedArea) && parsedArea > 0
            ? {
                area_sqm: areaSqm,
                avg_sale_price_m2_brl: matchedFz.avg_sale_price_m2_brl ?? null,
                avg_rent_price_m2_brl: matchedFz.avg_rent_price_m2_brl ?? null,
                gross_yield_pct: matchedFz.gross_yield_pct ?? null,
              }
            : null,
        sensitivity_x_axis: overrides?.xAxis ?? xAxis,
        sensitivity_y_axis: overrides?.yAxis ?? yAxis,
        sensitivity_x_values: [],
        sensitivity_y_values: [],
      },
    };
  }

  async function runPreview(
    overrides?: Partial<{
      amortizationSystem: "cash" | "sac" | "price";
      xAxis: "vacancy_pct" | "interest_rate_annual_pct";
      yAxis: "appreciation_annual_pct";
    }>,
  ) {
    setErrorMessage(null);
    setStatusMessage(null);
    setIsLoading(true);
    try {
      const response = await previewUnderwriting(buildRequestPayload(overrides));
      setPreviewResult(response.result);
      setWarnings(response.warnings ?? []);
    } catch (err) {
      setErrorMessage(err instanceof Error ? err.message : "Failed to run underwriting preview.");
    } finally {
      setIsLoading(false);
    }
  }

  async function handleSave() {
    setErrorMessage(null);
    setStatusMessage(null);
    setIsLoading(true);
    try {
      const record = await saveUnderwriting(buildRequestPayload());
      setPreviewResult(record.result);
      setWarnings(record.warnings ?? []);
      setStatusMessage(`Saved snapshot ${record.underwriting_id.slice(0, 8)}…`);
      setSavedList(await listUnderwritings());
    } catch (err) {
      setErrorMessage(err instanceof Error ? err.message : "Failed to save underwriting snapshot.");
    } finally {
      setIsLoading(false);
    }
  }

  async function handleFetchLiveRates() {
    setErrorMessage(null);
    setStatusMessage(null);
    setIsLoading(true);
    try {
      const [macro, tesouro, fz] = await Promise.all([
        fetchMacroBenchmark(),
        fetchTesouroIpcaCurve(),
        fetchFipeZapBenchmarks(city, propertySegment),
      ]);
      const nextProv: BenchmarkProvenance[] = [macro.provenance, tesouro.provenance, fz.provenance];
      setProvenance(nextProv);
      setFipezapData(fz);

      const resolvedIpca = macro.focus_ipca_median_pct ?? macro.ipca_12m_pct;
      if (resolvedIpca !== null && resolvedIpca !== undefined) {
        setIpcaPct(String(resolvedIpca));
      }
      if (macro.cdi_annual_pct ?? macro.selic_target_annual_pct) {
        setSelicCdiPct(String(macro.cdi_annual_pct ?? macro.selic_target_annual_pct));
      }
      if (macro.tr_annual_pct !== null && macro.tr_annual_pct !== undefined) {
        setTrAnnualPct(String(macro.tr_annual_pct));
      }
      const tesouroBonds = tesouro.bonds ?? [];
      if (tesouroBonds.length > 0) {
        const targetYears = Number(holdingYears) || 10;
        const bestBond = tesouroBonds.reduce((best, cur) =>
          Math.abs(Number(cur.years_to_maturity) - targetYears) <
          Math.abs(Number(best.years_to_maturity) - targetYears)
            ? cur
            : best,
        );
        setTesouroRealPct(String(bestBond.buy_real_rate_pct));
      }
      setStatusMessage(
        `Benchmarks refreshed (macro: ${macro.provenance.source}, Tesouro: ${tesouro.provenance.source}, FipeZAP: ${fz.provenance.source}).`,
      );
    } catch (err) {
      setErrorMessage(err instanceof Error ? err.message : "Failed to load market benchmarks.");
    } finally {
      setIsLoading(false);
    }
  }

  function handleAutofillRentFromFipeZap() {
    const first = fipezapData?.items?.[0];
    const area = Number(areaSqm);
    if (!first?.avg_rent_price_m2_brl || !Number.isFinite(area) || area <= 0) {
      return;
    }
    const impliedRent = Number(first.avg_rent_price_m2_brl) * area;
    setMonthlyRent(impliedRent.toFixed(0));
    setStatusMessage(`Rent autofilled from FipeZAP (${first.city}, ${first.month}).`);
  }

  function handleImportAuditFii(audit: FIIMonthlyAuditSummary) {
    if (
      audit.monthly_recurring_yield_pct === null ||
      audit.monthly_recurring_yield_pct === undefined
    ) {
      setErrorMessage(
        `${audit.ticker} (${audit.reference_month}) lacks a verified Recurring Yield (missing share price).`,
      );
      return;
    }
    const next: EditableFiiRow = {
      rowId: makeFiiRowId(),
      ticker: audit.ticker,
      monthly_recurring_yield_pct: String(audit.monthly_recurring_yield_pct),
      expected_price_appreciation_annual_pct: audit.segment === "papel" ? "0" : ipcaPct,
      yield_source: "verified_audit_recurring",
      source_audit_id: audit.audit_id,
    };
    setFiiList((prev) => [...prev.filter((f) => f.ticker !== audit.ticker), next]);
    if (audit.yield_verification_status !== "verified_sustainable") {
      setStatusMessage(
        `Imported ${audit.ticker} Recurring Yield with caution: audit status is ${audit.yield_verification_status}.`,
      );
    }
  }

  async function handleLookupB3Quote() {
    const ticker = newFiiTicker.trim().toUpperCase();
    if (!ticker) {
      return;
    }
    setErrorMessage(null);
    try {
      const quote = await fetchFiiQuote(ticker);
      const monthlyYield = quote.trailing_monthly_headline_yield_pct ?? "0";
      setFiiList((prev) => [
        ...prev.filter((f) => f.ticker !== ticker),
        {
          rowId: makeFiiRowId(),
          ticker,
          monthly_recurring_yield_pct: String(monthlyYield),
          expected_price_appreciation_annual_pct: ipcaPct,
          yield_source: "unverified_headline_yield",
        },
      ]);
      setNewFiiTicker("");
      setStatusMessage(
        `Added ${ticker} from B3 quote (labeled unverified_headline_yield — not a verified Recurring Yield).`,
      );
    } catch (err) {
      setErrorMessage(err instanceof Error ? err.message : `Quote lookup failed for ${ticker}.`);
    }
  }

  async function handleLoadSaved(underwritingId: string) {
    setErrorMessage(null);
    try {
      const rec = await getUnderwriting(underwritingId);
      setName(rec.name);
      setCity(rec.city ?? "");
      setPropertySegment(rec.property_segment ?? "residential");
      setPurchasePrice(String(rec.inputs.purchase_price_brl));
      setItbiPct(String(rec.inputs.itbi_pct ?? "3"));
      setNotaryPct(String(rec.inputs.notary_registry_pct ?? "1.5"));
      setInitialCapex(String(rec.inputs.initial_capex_brl ?? "0"));
      setDownPaymentPct(String(rec.inputs.down_payment_pct ?? "20"));
      setAmortizationSystem(rec.inputs.amortization_system ?? "sac");
      setLoanTermMonths(String(rec.inputs.loan_term_months ?? 360));
      setInterestRatePct(String(rec.inputs.interest_rate_annual_pct ?? "10.5"));
      setLoanIndexer(rec.inputs.loan_indexer ?? "tr");
      setTrAnnualPct(String(rec.inputs.tr_annual_pct ?? "0"));
      setLoanFeesBrl(String(rec.inputs.monthly_loan_insurance_and_admin_brl ?? "0"));
      setMonthlyRent(String(rec.inputs.monthly_gross_rent_brl));
      setRentGrowthPct(String(rec.inputs.rent_growth_annual_pct ?? "4.5"));
      setVacancyPct(String(rec.inputs.vacancy_allowance_pct ?? "8.33"));
      setManagementPct(String(rec.inputs.property_management_pct ?? "0"));
      setMaintenancePct(String(rec.inputs.maintenance_reserve_pct ?? "5"));
      setIptuAnnual(String(rec.inputs.property_tax_annual_brl ?? "0"));
      setCondoMonthly(String(rec.inputs.monthly_condo_fee_brl ?? "0"));
      setLandlordYearRound(Boolean(rec.inputs.landlord_pays_iptu_condo_year_round));
      setRentalTaxMode(rec.inputs.rental_tax_mode ?? "marginal_rate");
      setMarginalTaxPct(String(rec.inputs.marginal_rental_tax_pct ?? "27.5"));
      setHoldingYears(String(rec.inputs.holding_period_years ?? 10));
      setAppreciationPct(String(rec.inputs.expected_appreciation_annual_pct ?? "4.5"));
      setBrokeragePct(String(rec.inputs.selling_brokerage_pct ?? "6"));
      setRolloverExempt(Boolean(rec.inputs.apply_residential_rollover_exemption));
      setIpcaPct(String(rec.inputs.expected_ipca_annual_pct ?? "4.5"));
      setSelicCdiPct(String(rec.inputs.selic_cdi_annual_pct));
      setTesouroRealPct(String(rec.inputs.tesouro_ipca_real_rate_pct ?? "6.5"));
      setB3CustodyPct(String(rec.inputs.tesouro_b3_custody_fee_pct ?? "0.20"));
      setFiiList(rec.inputs.fii_benchmarks.map((f) => ({ ...f, rowId: makeFiiRowId() })));
      setProvenance(rec.benchmark_provenance ?? []);
      setPreviewResult(rec.result);
      setWarnings(rec.warnings ?? []);
    } catch (err) {
      setErrorMessage(err instanceof Error ? err.message : "Failed to load underwriting.");
    }
  }

  async function handleDeleteSaved(underwritingId: string) {
    setErrorMessage(null);
    try {
      await deleteUnderwriting(underwritingId);
      setSavedList(await listUnderwritings());
    } catch (err) {
      setErrorMessage(err instanceof Error ? err.message : "Failed to delete underwriting.");
    }
  }

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h2 className="text-xl font-semibold text-white">Real Estate Underwriting</h2>
          <p className="text-xs text-slate-400">
            Direct Brazilian real estate vs. liquid FIIs &amp; Tesouro IPCA+ under Matched Cash-Flow
            Parity (PF, constant BRL).
          </p>
        </div>

        <div className="flex flex-wrap gap-2">
          <button
            type="button"
            onClick={() => void handleFetchLiveRates()}
            disabled={isLoading}
            className="rounded-lg border border-slate-700 bg-slate-900 px-3 py-2 text-xs font-medium text-slate-200 hover:bg-slate-800 disabled:opacity-50"
          >
            Fetch Live BCB &amp; Tesouro Rates
          </button>
          <button
            type="button"
            onClick={() => void runPreview()}
            disabled={isLoading}
            className="rounded-lg bg-emerald-600 px-3.5 py-2 text-xs font-semibold text-white hover:bg-emerald-500 disabled:opacity-50"
          >
            {isLoading ? "Computing…" : "Run Preview"}
          </button>
          <button
            type="button"
            onClick={() => void handleSave()}
            disabled={isLoading}
            className="rounded-lg border border-emerald-500/60 bg-emerald-500/10 px-3.5 py-2 text-xs font-semibold text-emerald-300 hover:bg-emerald-500/20 disabled:opacity-50"
          >
            Save Snapshot
          </button>
        </div>
      </div>

      {errorMessage && (
        <div className="rounded-lg border border-rose-500/50 bg-rose-500/10 p-3 text-xs text-rose-200">
          {errorMessage}
        </div>
      )}
      {statusMessage && (
        <div className="rounded-lg border border-emerald-500/40 bg-emerald-500/10 p-3 text-xs text-emerald-200">
          {statusMessage}
        </div>
      )}

      {provenance.length > 0 && (
        <div className="flex flex-wrap gap-2 text-[11px]">
          {provenance.map((p) => (
            <span
              key={p.dataset}
              className="rounded border border-slate-700 bg-slate-900 px-2 py-0.5 text-slate-300"
            >
              {p.dataset}: <strong className="text-white">{p.source}</strong>
              {p.as_of_date ? ` (${p.as_of_date})` : ""}
              {p.stale ? " · stale" : ""}
            </span>
          ))}
        </div>
      )}

      <div className="grid grid-cols-1 gap-6 lg:grid-cols-4">
        <div className="space-y-4 lg:col-span-3">
          <div className="grid grid-cols-1 gap-4 md:grid-cols-2">
            {/* Property & Closing */}
            <fieldset className="space-y-3 rounded-xl border border-slate-800 bg-slate-900/60 p-4 text-xs">
              <legend className="px-1 font-semibold text-emerald-300">
                Property, Closing &amp; FipeZAP
              </legend>
              <label className="block">
                <span className="text-slate-400">Scenario Name</span>
                <input
                  value={name}
                  onChange={(e) => setName(e.target.value)}
                  className="mt-1 w-full rounded border border-slate-700 bg-slate-950 px-2.5 py-1.5 text-white"
                />
              </label>
              <div className="grid grid-cols-3 gap-2">
                <label className="col-span-2 block">
                  <span className="text-slate-400">City</span>
                  <input
                    value={city}
                    onChange={(e) => setCity(e.target.value)}
                    className="mt-1 w-full rounded border border-slate-700 bg-slate-950 px-2 py-1.5 text-white"
                  />
                </label>
                <label className="block">
                  <span className="text-slate-400">Area (m²)</span>
                  <input
                    type="number"
                    value={areaSqm}
                    onChange={(e) => setAreaSqm(e.target.value)}
                    className="mt-1 w-full rounded border border-slate-700 bg-slate-950 px-2 py-1.5 font-mono text-white"
                  />
                </label>
              </div>
              <div className="grid grid-cols-2 gap-2">
                <label className="block">
                  <span className="text-slate-400">Segment</span>
                  <select
                    value={propertySegment}
                    onChange={(e) =>
                      setPropertySegment(e.target.value as "residential" | "commercial")
                    }
                    className="mt-1 w-full rounded border border-slate-700 bg-slate-950 px-2 py-1.5 text-white"
                  >
                    <option value="residential">Residential</option>
                    <option value="commercial">Commercial</option>
                  </select>
                </label>
                <label className="block">
                  <span className="text-slate-400">Purchase Price (BRL)</span>
                  <input
                    type="number"
                    value={purchasePrice}
                    onChange={(e) => setPurchasePrice(e.target.value)}
                    className="mt-1 w-full rounded border border-slate-700 bg-slate-950 px-2 py-1.5 font-mono text-white"
                  />
                </label>
              </div>
              <div className="grid grid-cols-3 gap-2">
                <label className="block">
                  <span className="text-slate-400">ITBI (%)</span>
                  <input
                    type="number"
                    step="0.1"
                    value={itbiPct}
                    onChange={(e) => setItbiPct(e.target.value)}
                    className="mt-1 w-full rounded border border-slate-700 bg-slate-950 px-2 py-1.5 font-mono text-white"
                  />
                </label>
                <label className="block">
                  <span className="text-slate-400">Notary (%)</span>
                  <input
                    type="number"
                    step="0.1"
                    value={notaryPct}
                    onChange={(e) => setNotaryPct(e.target.value)}
                    className="mt-1 w-full rounded border border-slate-700 bg-slate-950 px-2 py-1.5 font-mono text-white"
                  />
                </label>
                <label className="block">
                  <span className="text-slate-400">Initial Capex</span>
                  <input
                    type="number"
                    value={initialCapex}
                    onChange={(e) => setInitialCapex(e.target.value)}
                    className="mt-1 w-full rounded border border-slate-700 bg-slate-950 px-2 py-1.5 font-mono text-white"
                  />
                </label>
              </div>
              {fipezapData?.items?.[0]?.avg_rent_price_m2_brl && (
                <button
                  type="button"
                  onClick={handleAutofillRentFromFipeZap}
                  className="rounded border border-slate-700 bg-slate-800 px-2.5 py-1 text-[11px] text-emerald-300 hover:bg-slate-700"
                >
                  Autofill Rent from FipeZAP (R$ {fipezapData.items[0].avg_rent_price_m2_brl}/m²)
                </button>
              )}
            </fieldset>

            {/* Financing */}
            <fieldset className="space-y-3 rounded-xl border border-slate-800 bg-slate-900/60 p-4 text-xs">
              <legend className="px-1 font-semibold text-emerald-300">
                Financing (Cash / SAC / PRICE)
              </legend>
              <div className="grid grid-cols-2 gap-2">
                <label className="block">
                  <span className="text-slate-400">System</span>
                  <select
                    value={amortizationSystem}
                    onChange={(e) => {
                      const next = e.target.value as "cash" | "sac" | "price";
                      setAmortizationSystem(next);
                      if (next === "cash") {
                        setDownPaymentPct("100");
                        setLoanTermMonths("0");
                      } else if (downPaymentPct === "100") {
                        setDownPaymentPct("20");
                        setLoanTermMonths("360");
                      }
                    }}
                    className="mt-1 w-full rounded border border-slate-700 bg-slate-950 px-2 py-1.5 text-white"
                  >
                    <option value="sac">SAC</option>
                    <option value="price">PRICE</option>
                    <option value="cash">Cash (100%)</option>
                  </select>
                </label>
                <label className="block">
                  <span className="text-slate-400">Down Payment (%)</span>
                  <input
                    type="number"
                    min="10"
                    max="100"
                    value={downPaymentPct}
                    disabled={amortizationSystem === "cash"}
                    onChange={(e) => setDownPaymentPct(e.target.value)}
                    className="mt-1 w-full rounded border border-slate-700 bg-slate-950 px-2 py-1.5 font-mono text-white disabled:opacity-50"
                  />
                </label>
              </div>
              <div className="grid grid-cols-3 gap-2">
                <label className="block">
                  <span className="text-slate-400">Term (mo)</span>
                  <input
                    type="number"
                    value={loanTermMonths}
                    disabled={amortizationSystem === "cash"}
                    onChange={(e) => setLoanTermMonths(e.target.value)}
                    className="mt-1 w-full rounded border border-slate-700 bg-slate-950 px-2 py-1.5 font-mono text-white disabled:opacity-50"
                  />
                </label>
                <label className="block">
                  <span className="text-slate-400">Rate (% p.a.)</span>
                  <input
                    type="number"
                    step="0.1"
                    value={interestRatePct}
                    onChange={(e) => setInterestRatePct(e.target.value)}
                    className="mt-1 w-full rounded border border-slate-700 bg-slate-950 px-2 py-1.5 font-mono text-white"
                  />
                </label>
                <label className="block">
                  <span className="text-slate-400">Indexer</span>
                  <select
                    value={loanIndexer}
                    onChange={(e) => setLoanIndexer(e.target.value as "tr" | "ipca" | "fixed")}
                    className="mt-1 w-full rounded border border-slate-700 bg-slate-950 px-2 py-1.5 text-white"
                  >
                    <option value="tr">TR</option>
                    <option value="ipca">IPCA</option>
                    <option value="fixed">Fixed</option>
                  </select>
                </label>
              </div>
              <div className="grid grid-cols-2 gap-2">
                <label className="block">
                  <span className="text-slate-400">TR (% p.a.)</span>
                  <input
                    type="number"
                    step="0.1"
                    value={trAnnualPct}
                    onChange={(e) => setTrAnnualPct(e.target.value)}
                    className="mt-1 w-full rounded border border-slate-700 bg-slate-950 px-2 py-1.5 font-mono text-white"
                  />
                </label>
                <label className="block">
                  <span className="text-slate-400">MIP+DFI+Admin / mo</span>
                  <input
                    type="number"
                    value={loanFeesBrl}
                    onChange={(e) => setLoanFeesBrl(e.target.value)}
                    className="mt-1 w-full rounded border border-slate-700 bg-slate-950 px-2 py-1.5 font-mono text-white"
                  />
                </label>
              </div>
            </fieldset>

            {/* Operations & PF Tax */}
            <fieldset className="space-y-3 rounded-xl border border-slate-800 bg-slate-900/60 p-4 text-xs">
              <legend className="px-1 font-semibold text-emerald-300">
                Operations, Exit &amp; PF Tax
              </legend>
              <div className="grid grid-cols-3 gap-2">
                <label className="block">
                  <span className="text-slate-400">Gross Rent / mo</span>
                  <input
                    type="number"
                    value={monthlyRent}
                    onChange={(e) => setMonthlyRent(e.target.value)}
                    className="mt-1 w-full rounded border border-slate-700 bg-slate-950 px-2 py-1.5 font-mono text-white"
                  />
                </label>
                <label className="block">
                  <span className="text-slate-400">Vacancy (%)</span>
                  <input
                    type="number"
                    step="0.1"
                    value={vacancyPct}
                    onChange={(e) => setVacancyPct(e.target.value)}
                    className="mt-1 w-full rounded border border-slate-700 bg-slate-950 px-2 py-1.5 font-mono text-white"
                  />
                </label>
                <label className="block">
                  <span className="text-slate-400">Horizon (yrs)</span>
                  <input
                    type="number"
                    min="1"
                    max="50"
                    value={holdingYears}
                    onChange={(e) => setHoldingYears(e.target.value)}
                    className="mt-1 w-full rounded border border-slate-700 bg-slate-950 px-2 py-1.5 font-mono text-white"
                  />
                </label>
              </div>
              <div className="grid grid-cols-3 gap-2">
                <label className="block">
                  <span className="text-slate-400">Mgmt Fee (%)</span>
                  <input
                    type="number"
                    step="0.5"
                    value={managementPct}
                    onChange={(e) => setManagementPct(e.target.value)}
                    className="mt-1 w-full rounded border border-slate-700 bg-slate-950 px-2 py-1.5 font-mono text-white"
                  />
                </label>
                <label className="block">
                  <span className="text-slate-400">Maint. (%)</span>
                  <input
                    type="number"
                    step="0.5"
                    value={maintenancePct}
                    onChange={(e) => setMaintenancePct(e.target.value)}
                    className="mt-1 w-full rounded border border-slate-700 bg-slate-950 px-2 py-1.5 font-mono text-white"
                  />
                </label>
                <label className="block">
                  <span className="text-slate-400">Brokerage (%)</span>
                  <input
                    type="number"
                    step="0.5"
                    value={brokeragePct}
                    onChange={(e) => setBrokeragePct(e.target.value)}
                    className="mt-1 w-full rounded border border-slate-700 bg-slate-950 px-2 py-1.5 font-mono text-white"
                  />
                </label>
              </div>
              <div className="grid grid-cols-3 gap-2">
                <label className="block">
                  <span className="text-slate-400">IPTU / yr</span>
                  <input
                    type="number"
                    value={iptuAnnual}
                    onChange={(e) => setIptuAnnual(e.target.value)}
                    className="mt-1 w-full rounded border border-slate-700 bg-slate-950 px-2 py-1.5 font-mono text-white"
                  />
                </label>
                <label className="block">
                  <span className="text-slate-400">Condo / mo</span>
                  <input
                    type="number"
                    value={condoMonthly}
                    onChange={(e) => setCondoMonthly(e.target.value)}
                    className="mt-1 w-full rounded border border-slate-700 bg-slate-950 px-2 py-1.5 font-mono text-white"
                  />
                </label>
                <label className="block">
                  <span className="text-slate-400">Apprec. (% p.a.)</span>
                  <input
                    type="number"
                    step="0.1"
                    value={appreciationPct}
                    onChange={(e) => setAppreciationPct(e.target.value)}
                    className="mt-1 w-full rounded border border-slate-700 bg-slate-950 px-2 py-1.5 font-mono text-white"
                  />
                </label>
              </div>
              <div className="grid grid-cols-2 gap-2">
                <label className="block">
                  <span className="text-slate-400">Carnê-Leão Mode</span>
                  <select
                    value={rentalTaxMode}
                    onChange={(e) =>
                      setRentalTaxMode(
                        e.target.value as "marginal_rate" | "standalone_progressive_table",
                      )
                    }
                    className="mt-1 w-full rounded border border-slate-700 bg-slate-950 px-2 py-1.5 text-white"
                  >
                    <option value="marginal_rate">Marginal Rate</option>
                    <option value="standalone_progressive_table">Progressive Table</option>
                  </select>
                </label>
                <label className="block">
                  <span className="text-slate-400">Marginal IR (%)</span>
                  <input
                    type="number"
                    step="0.5"
                    value={marginalTaxPct}
                    onChange={(e) => setMarginalTaxPct(e.target.value)}
                    className="mt-1 w-full rounded border border-slate-700 bg-slate-950 px-2 py-1.5 font-mono text-white"
                  />
                </label>
              </div>
              <div className="flex flex-wrap gap-4 text-[11px] text-slate-300">
                <label className="flex items-center gap-1.5">
                  <input
                    type="checkbox"
                    checked={landlordYearRound}
                    onChange={(e) => setLandlordYearRound(e.target.checked)}
                  />
                  Owner pays IPTU/Condo year-round
                </label>
                <label className="flex items-center gap-1.5">
                  <input
                    type="checkbox"
                    checked={rolloverExempt}
                    onChange={(e) => setRolloverExempt(e.target.checked)}
                  />
                  Lei 11.196 rollover exemption
                </label>
              </div>
            </fieldset>

            {/* Macro & Liquid Benchmarks */}
            <fieldset className="space-y-3 rounded-xl border border-slate-800 bg-slate-900/60 p-4 text-xs">
              <legend className="px-1 font-semibold text-emerald-300">
                Macro, Tesouro IPCA+ &amp; FIIs
              </legend>
              <div className="grid grid-cols-2 gap-2">
                <label className="block">
                  <span className="text-slate-400">Expected IPCA (% p.a.)</span>
                  <input
                    type="number"
                    step="0.1"
                    value={ipcaPct}
                    onChange={(e) => setIpcaPct(e.target.value)}
                    className="mt-1 w-full rounded border border-slate-700 bg-slate-950 px-2 py-1.5 font-mono text-white"
                  />
                </label>
                <label className="block">
                  <span className="text-slate-400">Rent Growth (% p.a.)</span>
                  <input
                    type="number"
                    step="0.1"
                    value={rentGrowthPct}
                    onChange={(e) => setRentGrowthPct(e.target.value)}
                    className="mt-1 w-full rounded border border-slate-700 bg-slate-950 px-2 py-1.5 font-mono text-white"
                  />
                </label>
              </div>
              <div className="grid grid-cols-3 gap-2">
                <label className="block">
                  <span className="text-slate-400">Selic/CDI (%)</span>
                  <input
                    type="number"
                    step="0.1"
                    value={selicCdiPct}
                    onChange={(e) => setSelicCdiPct(e.target.value)}
                    className="mt-1 w-full rounded border border-slate-700 bg-slate-950 px-2 py-1.5 font-mono text-white"
                  />
                </label>
                <label className="block">
                  <span className="text-slate-400">IPCA+ Real (%)</span>
                  <input
                    type="number"
                    step="0.05"
                    value={tesouroRealPct}
                    onChange={(e) => setTesouroRealPct(e.target.value)}
                    className="mt-1 w-full rounded border border-slate-700 bg-slate-950 px-2 py-1.5 font-mono text-white"
                  />
                </label>
                <label className="block">
                  <span className="text-slate-400">B3 Fee (%)</span>
                  <input
                    type="number"
                    step="0.05"
                    value={b3CustodyPct}
                    onChange={(e) => setB3CustodyPct(e.target.value)}
                    className="mt-1 w-full rounded border border-slate-700 bg-slate-950 px-2 py-1.5 font-mono text-white"
                  />
                </label>
              </div>

              <div className="space-y-2 border-t border-slate-800 pt-2">
                <p className="text-[11px] font-medium text-slate-300">Liquid FII Peers</p>
                {fiiList.map((fii) => (
                  <div key={fii.rowId} className="flex items-center gap-1.5">
                    <input
                      value={fii.ticker}
                      onChange={(e) =>
                        setFiiList((prev) =>
                          prev.map((row) =>
                            row.rowId === fii.rowId
                              ? { ...row, ticker: e.target.value.toUpperCase() }
                              : row,
                          ),
                        )
                      }
                      className="w-20 rounded border border-slate-700 bg-slate-950 px-2 py-1 font-mono text-white"
                    />
                    <input
                      type="number"
                      step="0.01"
                      value={fii.monthly_recurring_yield_pct}
                      onChange={(e) =>
                        setFiiList((prev) =>
                          prev.map((row) =>
                            row.rowId === fii.rowId
                              ? { ...row, monthly_recurring_yield_pct: e.target.value }
                              : row,
                          ),
                        )
                      }
                      title="Monthly Recurring Yield %"
                      className="w-20 rounded border border-slate-700 bg-slate-950 px-2 py-1 font-mono text-white"
                    />
                    <input
                      type="number"
                      step="0.1"
                      value={fii.expected_price_appreciation_annual_pct}
                      onChange={(e) =>
                        setFiiList((prev) =>
                          prev.map((row) =>
                            row.rowId === fii.rowId
                              ? { ...row, expected_price_appreciation_annual_pct: e.target.value }
                              : row,
                          ),
                        )
                      }
                      title="Annual Price Appreciation %"
                      className="w-20 rounded border border-slate-700 bg-slate-950 px-2 py-1 font-mono text-white"
                    />
                    <button
                      type="button"
                      disabled={fiiList.length <= 1}
                      onClick={() =>
                        setFiiList((prev) => prev.filter((row) => row.rowId !== fii.rowId))
                      }
                      className="rounded px-1.5 py-1 text-slate-400 hover:text-rose-300 disabled:opacity-30"
                    >
                      ×
                    </button>
                  </div>
                ))}

                <div className="flex gap-1.5">
                  <input
                    placeholder="Ticker (e.g. KNRI11)"
                    value={newFiiTicker}
                    onChange={(e) => setNewFiiTicker(e.target.value)}
                    className="flex-1 rounded border border-slate-700 bg-slate-950 px-2 py-1 font-mono text-white"
                  />
                  <button
                    type="button"
                    onClick={() => void handleLookupB3Quote()}
                    className="rounded border border-slate-700 bg-slate-800 px-2 py-1 text-[11px] text-slate-200 hover:bg-slate-700"
                  >
                    B3 Quote
                  </button>
                  <button
                    type="button"
                    onClick={() =>
                      setFiiList((prev) => [
                        ...prev,
                        {
                          rowId: makeFiiRowId(),
                          ticker: newFiiTicker.trim().toUpperCase() || `FII${prev.length + 1}11`,
                          monthly_recurring_yield_pct: "0.70",
                          expected_price_appreciation_annual_pct: ipcaPct,
                          yield_source: "manual_recurring",
                        },
                      ])
                    }
                    className="rounded border border-slate-700 bg-slate-800 px-2 py-1 text-[11px] text-emerald-300 hover:bg-slate-700"
                  >
                    + Add
                  </button>
                </div>

                {fiiAudits.length > 0 && (
                  <div className="flex flex-wrap gap-1 pt-1">
                    {fiiAudits.slice(0, 5).map((audit) => (
                      <button
                        key={audit.audit_id}
                        type="button"
                        onClick={() => handleImportAuditFii(audit)}
                        className="rounded border border-emerald-700/60 bg-emerald-950/50 px-2 py-0.5 text-[10px] text-emerald-200 hover:bg-emerald-900/60"
                      >
                        Import {audit.ticker} ({audit.reference_month})
                      </button>
                    ))}
                  </div>
                )}
              </div>
            </fieldset>
          </div>

          {previewResult && (
            <div className="space-y-4">
              <OpportunityCostMatrix result={previewResult} warnings={warnings} />
              <CashFlowSchedulePanel
                result={previewResult}
                currentSystem={amortizationSystem}
                onSwitchSystem={(next) => {
                  setAmortizationSystem(next);
                  void runPreview({ amortizationSystem: next });
                }}
              />
              <SensitivityGridPanel
                grid={previewResult.sensitivity_grid}
                onChangeAxes={(nextX, nextY) => {
                  setXAxis(nextX);
                  setYAxis(nextY);
                  void runPreview({ xAxis: nextX, yAxis: nextY });
                }}
              />
            </div>
          )}
        </div>

        {/* Saved Scenarios Sidebar */}
        <aside className="space-y-3 rounded-xl border border-slate-800 bg-slate-900/60 p-4">
          <h3 className="text-sm font-semibold text-white">Saved Scenarios</h3>
          {savedList.length === 0 ? (
            <p className="text-xs text-slate-400">
              No saved Real Estate Underwritings yet. Run a preview and click Save Snapshot.
            </p>
          ) : (
            <ul className="space-y-2">
              {savedList.map((item) => (
                <li
                  key={item.underwriting_id}
                  className="rounded-lg border border-slate-800 bg-slate-950/60 p-2.5 text-xs"
                >
                  <button
                    type="button"
                    onClick={() => void handleLoadSaved(item.underwriting_id)}
                    className="w-full text-left"
                  >
                    <p className="font-medium text-white hover:text-emerald-300">{item.name}</p>
                    <p className="mt-0.5 font-mono text-[11px] text-slate-400">
                      {item.amortization_system.toUpperCase()} · {item.holding_period_years}y ·{" "}
                      {item.real_spread_vs_tesouro_pct !== null &&
                      item.real_spread_vs_tesouro_pct !== undefined
                        ? `${Number(item.real_spread_vs_tesouro_pct).toFixed(2)} pp`
                        : "—"}
                    </p>
                  </button>
                  <div className="mt-1.5 flex justify-end">
                    <button
                      type="button"
                      onClick={() => void handleDeleteSaved(item.underwriting_id)}
                      className="text-[10px] text-slate-500 hover:text-rose-300"
                    >
                      Delete
                    </button>
                  </div>
                </li>
              ))}
            </ul>
          )}
        </aside>
      </div>
    </div>
  );
}
