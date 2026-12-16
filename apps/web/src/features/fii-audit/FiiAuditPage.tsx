import { useEffect, useState } from "react";
import {
  type CitationAnchor,
  type FIIMonthlyAuditRecord,
  type FIIMonthlyAuditSummary,
  getDocumentContentUrl,
  getFiiAudit,
  listFiiAudits,
  type ParserChoice,
  recalculateFiiAudit,
  uploadFiiAudit,
} from "./api";
import { DreBreakdownTable } from "./DreBreakdownTable";
import { PdfCitationViewer } from "./PdfCitationViewer";
import { YieldScorecard } from "./YieldScorecard";

interface FiiAuditPageProps {
  initialAudit?: FIIMonthlyAuditRecord | null;
}

function findFirstAnchor(record: FIIMonthlyAuditRecord | null): CitationAnchor | null {
  if (!record) {
    return null;
  }
  const metrics = [
    record.extracted_report.recurring_revenues_brl,
    record.extracted_report.headline_distribution_per_share_brl,
    record.extracted_report.closing_share_price_brl,
    record.extracted_report.shares_outstanding,
  ];
  for (const metric of metrics) {
    const first = metric.citations?.[0];
    if (first) {
      return first;
    }
  }
  return null;
}

export function FiiAuditPage({ initialAudit = null }: FiiAuditPageProps) {
  const [selectedFile, setSelectedFile] = useState<File | null>(null);
  const [priceInput, setPriceInput] = useState("");
  const [parser, setParser] = useState<ParserChoice | "">("");
  const [forceReextract, setForceReextract] = useState(false);

  const [activeAudit, setActiveAudit] = useState<FIIMonthlyAuditRecord | null>(initialAudit);
  const [recentAudits, setRecentAudits] = useState<FIIMonthlyAuditSummary[]>([]);
  const [selectedAnchor, setSelectedAnchor] = useState<CitationAnchor | null>(() =>
    findFirstAnchor(initialAudit),
  );
  const [isSubmitting, setIsSubmitting] = useState(false);
  const [isRecalculating, setIsRecalculating] = useState(false);
  const [errorMessage, setErrorMessage] = useState<string | null>(null);

  useEffect(() => {
    if (initialAudit !== null) {
      return;
    }
    const controller = new AbortController();
    void listFiiAudits(controller.signal)
      .then((summaries) => {
        if (!controller.signal.aborted) {
          setRecentAudits(summaries);
        }
      })
      .catch(() => {
        // Ignore initial list failure when API server is offline during static/unit runs.
      });
    return () => {
      controller.abort();
    };
  }, [initialAudit]);

  async function handleUpload(event: React.FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!selectedFile) {
      setErrorMessage("Select a FII Relatório Gerencial PDF before running an audit.");
      return;
    }
    setErrorMessage(null);
    setIsSubmitting(true);
    try {
      const record = await uploadFiiAudit({
        file: selectedFile,
        referenceSharePriceBrl: priceInput,
        parser: parser === "" ? undefined : parser,
        forceReextract,
      });
      setActiveAudit(record);
      setSelectedAnchor(findFirstAnchor(record));
      const summaries = await listFiiAudits();
      setRecentAudits(summaries);
    } catch (err) {
      setErrorMessage(err instanceof Error ? err.message : "Failed to audit PDF.");
    } finally {
      setIsSubmitting(false);
    }
  }

  async function handleSelectRecent(auditId: string) {
    setErrorMessage(null);
    try {
      const record = await getFiiAudit(auditId);
      setActiveAudit(record);
      setSelectedAnchor(findFirstAnchor(record));
    } catch (err) {
      setErrorMessage(err instanceof Error ? err.message : "Failed to load audit.");
    }
  }

  async function handleRecalculate(newPriceBrl: string | null) {
    if (!activeAudit) {
      return;
    }
    setErrorMessage(null);
    setIsRecalculating(true);
    try {
      const updated = await recalculateFiiAudit(activeAudit.audit_id, newPriceBrl);
      setActiveAudit(updated);
    } catch (err) {
      setErrorMessage(err instanceof Error ? err.message : "Failed to recalculate yields.");
    } finally {
      setIsRecalculating(false);
    }
  }

  return (
    <div className="space-y-6">
      <section className="rounded-xl border border-slate-800 bg-slate-900/70 p-5">
        <h2 className="text-sm font-semibold uppercase tracking-wider text-slate-300">
          FII Relatório Gerencial Audit
        </h2>
        <form onSubmit={handleUpload} className="mt-4 flex flex-wrap items-end gap-4">
          <div className="min-w-60 flex-1">
            <label htmlFor="fii-pdf-upload" className="block text-xs font-medium text-slate-300">
              Relatório Gerencial PDF
            </label>
            <input
              id="fii-pdf-upload"
              type="file"
              accept="application/pdf,.pdf"
              onChange={(event) => setSelectedFile(event.target.files?.[0] ?? null)}
              className="mt-1 block w-full rounded-md border border-slate-700 bg-slate-950 px-3 py-1.5 text-sm text-slate-200 file:mr-3 file:rounded file:border-0 file:bg-slate-800 file:px-2.5 file:py-1 file:text-xs file:font-medium file:text-slate-200"
            />
          </div>

          <div>
            <label
              htmlFor="fii-price-override"
              className="block text-xs font-medium text-slate-300"
            >
              Share Price Override (BRL, optional)
            </label>
            <input
              id="fii-price-override"
              type="text"
              inputMode="decimal"
              placeholder="e.g. 158.00"
              value={priceInput}
              onChange={(event) => setPriceInput(event.target.value)}
              className="mt-1 w-40 rounded-md border border-slate-700 bg-slate-950 px-3 py-1.5 font-mono text-sm text-white placeholder:text-slate-500"
            />
          </div>

          <div>
            <label htmlFor="fii-parser-select" className="block text-xs font-medium text-slate-300">
              DocumentParser
            </label>
            <select
              id="fii-parser-select"
              value={parser}
              onChange={(event) => setParser(event.target.value as ParserChoice | "")}
              className="mt-1 rounded-md border border-slate-700 bg-slate-950 px-3 py-1.5 text-sm text-white"
            >
              <option value="">Server default (auto)</option>
              <option value="pdfplumber">pdfplumber (fast)</option>
              <option value="docling">docling (deep layout)</option>
            </select>
          </div>

          <label
            htmlFor="fii-force-reextract"
            className="flex items-center gap-2 pb-1.5 text-xs text-slate-300"
          >
            <input
              id="fii-force-reextract"
              type="checkbox"
              checked={forceReextract}
              onChange={(event) => setForceReextract(event.target.checked)}
              className="rounded border-slate-700 bg-slate-950"
            />
            Force re-extract
          </label>

          <button
            type="submit"
            disabled={isSubmitting}
            className="rounded-md bg-emerald-600 px-4 py-2 text-sm font-medium text-white transition hover:bg-emerald-500 disabled:cursor-not-allowed disabled:opacity-50"
          >
            {isSubmitting ? "Auditing PDF..." : "Audit FII PDF"}
          </button>
        </form>

        {recentAudits.length > 0 ? (
          <div className="mt-4 flex flex-wrap items-center gap-2 border-t border-slate-800/80 pt-3">
            <span className="text-xs text-slate-400">Recent Workspace Audits:</span>
            {recentAudits.map((item) => (
              <button
                key={item.audit_id}
                type="button"
                onClick={() => void handleSelectRecent(item.audit_id)}
                className={`rounded-full border px-3 py-0.5 font-mono text-xs transition ${
                  activeAudit?.audit_id === item.audit_id
                    ? "border-emerald-500/50 bg-emerald-500/15 text-emerald-200"
                    : "border-slate-700 bg-slate-800/70 text-slate-300 hover:border-slate-500"
                }`}
              >
                {item.ticker} ({item.reference_month})
              </button>
            ))}
          </div>
        ) : null}

        {errorMessage ? (
          <div
            role="alert"
            className="mt-4 rounded-md border border-rose-500/40 bg-rose-500/10 px-4 py-2.5 text-sm text-rose-200"
          >
            {errorMessage}
          </div>
        ) : null}
      </section>

      {activeAudit ? (
        <div className="grid grid-cols-1 gap-6 lg:grid-cols-12">
          <div className="space-y-6 lg:col-span-7">
            <YieldScorecard
              key={activeAudit.audit_id}
              record={activeAudit}
              onRecalculate={handleRecalculate}
              isRecalculating={isRecalculating}
            />
            <DreBreakdownTable
              record={activeAudit}
              selectedAnchor={selectedAnchor}
              onSelectAnchor={setSelectedAnchor}
            />
          </div>
          <div className="lg:col-span-5">
            <PdfCitationViewer
              pdfUrl={getDocumentContentUrl(activeAudit.document_sha256)}
              pageCount={activeAudit.page_count}
              activeAnchor={selectedAnchor}
            />
          </div>
        </div>
      ) : null}
    </div>
  );
}
