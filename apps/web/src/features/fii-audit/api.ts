import type { components } from "../../api/schema";

type Schemas = components["schemas"];

export type FIIMonthlyAuditRecord = components["schemas"]["FIIMonthlyAuditRecord"];
export type FIIMonthlyAuditSummary = components["schemas"]["FIIMonthlyAuditSummary"];
export type FIIExtractedReport = components["schemas"]["FIIExtractedReport"];
export type FIIYieldVerification = components["schemas"]["FIIYieldVerification"];
export type GroundedMetric = components["schemas"]["GroundedMetric"];
export type CitationAnchor = components["schemas"]["CitationAnchor"];
export type ParserChoice = NonNullable<
  Schemas["Body_create_fii_audit_api_v1_fii_audits_post"]["parser"]
>;
export type RecalculateFiiAuditBody = Schemas["RecalculateFIIAuditRequest"];

export interface UploadFiiAuditParams {
  file: File;
  referenceSharePriceBrl?: string;
  parser?: ParserChoice;
  forceReextract?: boolean;
}

async function readErrorMessage(response: Response): Promise<string> {
  try {
    const body = (await response.json()) as { detail?: unknown };
    if (typeof body.detail === "string" && body.detail.length > 0) {
      return body.detail;
    }
  } catch {
    // Fall back to HTTP status text when body is not JSON.
  }
  return `Request failed (${response.status} ${response.statusText})`;
}

export async function uploadFiiAudit(params: UploadFiiAuditParams): Promise<FIIMonthlyAuditRecord> {
  const formData = new FormData();
  formData.append("file", params.file);

  const trimmedPrice = params.referenceSharePriceBrl?.trim();
  if (trimmedPrice) {
    formData.append("reference_share_price_brl", trimmedPrice);
  }
  if (params.parser) {
    formData.append("parser", params.parser);
  }
  formData.append("force_reextract", params.forceReextract ? "true" : "false");

  const response = await fetch("/api/v1/fii/audits", {
    method: "POST",
    body: formData,
  });
  if (!response.ok) {
    throw new Error(await readErrorMessage(response));
  }
  return (await response.json()) as FIIMonthlyAuditRecord;
}

export async function listFiiAudits(signal?: AbortSignal): Promise<FIIMonthlyAuditSummary[]> {
  const response = await fetch("/api/v1/fii/audits", { signal });
  if (!response.ok) {
    throw new Error(await readErrorMessage(response));
  }
  return (await response.json()) as FIIMonthlyAuditSummary[];
}

export async function getFiiAudit(auditId: string): Promise<FIIMonthlyAuditRecord> {
  const response = await fetch(`/api/v1/fii/audits/${encodeURIComponent(auditId)}`);
  if (!response.ok) {
    throw new Error(await readErrorMessage(response));
  }
  return (await response.json()) as FIIMonthlyAuditRecord;
}

export async function recalculateFiiAudit(
  auditId: string,
  referenceSharePriceBrl: string | null,
): Promise<FIIMonthlyAuditRecord> {
  const response = await fetch(`/api/v1/fii/audits/${encodeURIComponent(auditId)}/recalculate`, {
    method: "POST",
    headers: {
      "Content-Type": "application/json",
    },
    body: JSON.stringify({
      reference_share_price_brl: referenceSharePriceBrl,
    } satisfies RecalculateFiiAuditBody),
  });
  if (!response.ok) {
    throw new Error(await readErrorMessage(response));
  }
  return (await response.json()) as FIIMonthlyAuditRecord;
}

export function getDocumentContentUrl(documentSha256: string): string {
  return `/api/v1/documents/${encodeURIComponent(documentSha256)}/content`;
}
