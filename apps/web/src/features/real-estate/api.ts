import type { components } from "../../api/schema";

type Schemas = components["schemas"];

export type RealEstateUnderwritingRequest = Schemas["RealEstateUnderwritingRequest"];
export type RealEstateUnderwritingInput = Schemas["RealEstateUnderwritingInput-Input"];
export type RealEstateUnderwritingPreviewResponse =
  Schemas["RealEstateUnderwritingPreviewResponse"];
export type RealEstateUnderwritingRecord = Schemas["RealEstateUnderwritingRecord"];
export type RealEstateUnderwritingResult = Schemas["RealEstateUnderwritingResult"];
export type RealEstateUnderwritingSummary = Schemas["RealEstateUnderwritingSummary"];
export type OpportunityCostLegResult = Schemas["OpportunityCostLegResult"];
export type AnnualCashFlowRow = Schemas["AnnualCashFlowRow"];
export type AmortizationComparisonSummary = Schemas["AmortizationComparisonSummary"];
export type FipeZapComparisonResult = Schemas["FipeZapComparisonResult"];
export type SensitivityGrid = Schemas["SensitivityGrid"];
export type FiiBenchmarkInput = Schemas["FiiBenchmarkInput-Input"];
export type MacroBenchmarkSnapshot = Schemas["MacroBenchmarkSnapshot"];
export type TesouroIpcaCurveSnapshot = Schemas["TesouroIpcaCurveSnapshot"];
export type FipeZapSnapshot = Schemas["FipeZapSnapshot"];
export type B3QuoteSnapshot = Schemas["B3QuoteSnapshot"];
export type BenchmarkProvenance = Schemas["BenchmarkProvenance"];

async function readErrorMessage(response: Response): Promise<string> {
  try {
    const body = (await response.json()) as { detail?: unknown };
    if (typeof body.detail === "string" && body.detail.length > 0) {
      return body.detail;
    }
  } catch {
    // Ignore non-JSON error responses.
  }
  return `Request failed (${response.status} ${response.statusText})`;
}

export async function previewUnderwriting(
  payload: RealEstateUnderwritingRequest,
): Promise<RealEstateUnderwritingPreviewResponse> {
  const response = await fetch("/api/v1/real-estate/underwritings/preview", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
  });
  if (!response.ok) {
    throw new Error(await readErrorMessage(response));
  }
  return (await response.json()) as RealEstateUnderwritingPreviewResponse;
}

export async function saveUnderwriting(
  payload: RealEstateUnderwritingRequest,
): Promise<RealEstateUnderwritingRecord> {
  const response = await fetch("/api/v1/real-estate/underwritings", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
  });
  if (!response.ok) {
    throw new Error(await readErrorMessage(response));
  }
  return (await response.json()) as RealEstateUnderwritingRecord;
}

export async function listUnderwritings(
  signal?: AbortSignal,
): Promise<RealEstateUnderwritingSummary[]> {
  const response = await fetch("/api/v1/real-estate/underwritings", { signal });
  if (!response.ok) {
    throw new Error(await readErrorMessage(response));
  }
  return (await response.json()) as RealEstateUnderwritingSummary[];
}

export async function getUnderwriting(
  underwritingId: string,
): Promise<RealEstateUnderwritingRecord> {
  const response = await fetch(
    `/api/v1/real-estate/underwritings/${encodeURIComponent(underwritingId)}`,
  );
  if (!response.ok) {
    throw new Error(await readErrorMessage(response));
  }
  return (await response.json()) as RealEstateUnderwritingRecord;
}

export async function deleteUnderwriting(underwritingId: string): Promise<void> {
  const response = await fetch(
    `/api/v1/real-estate/underwritings/${encodeURIComponent(underwritingId)}`,
    { method: "DELETE" },
  );
  if (!response.ok) {
    throw new Error(await readErrorMessage(response));
  }
}

export async function fetchMacroBenchmark(): Promise<MacroBenchmarkSnapshot> {
  const response = await fetch("/api/v1/benchmarks/macro");
  if (!response.ok) {
    throw new Error(await readErrorMessage(response));
  }
  return (await response.json()) as MacroBenchmarkSnapshot;
}

export async function fetchTesouroIpcaCurve(): Promise<TesouroIpcaCurveSnapshot> {
  const response = await fetch("/api/v1/benchmarks/tesouro-ipca");
  if (!response.ok) {
    throw new Error(await readErrorMessage(response));
  }
  return (await response.json()) as TesouroIpcaCurveSnapshot;
}

export async function fetchFipeZapBenchmarks(
  city?: string,
  segment?: "residential" | "commercial",
): Promise<FipeZapSnapshot> {
  const params = new URLSearchParams();
  if (city?.trim()) {
    params.set("city", city.trim());
  }
  if (segment) {
    params.set("segment", segment);
  }
  const qs = params.toString();
  const response = await fetch(`/api/v1/benchmarks/fipezap${qs ? `?${qs}` : ""}`);
  if (!response.ok) {
    throw new Error(await readErrorMessage(response));
  }
  return (await response.json()) as FipeZapSnapshot;
}

export async function fetchFiiQuote(ticker: string): Promise<B3QuoteSnapshot> {
  const response = await fetch(
    `/api/v1/benchmarks/fii-quotes/${encodeURIComponent(ticker.trim().toUpperCase())}`,
  );
  if (!response.ok) {
    throw new Error(await readErrorMessage(response));
  }
  return (await response.json()) as B3QuoteSnapshot;
}
