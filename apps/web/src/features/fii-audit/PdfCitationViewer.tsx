import { useEffect, useState } from "react";
import { Document, Page } from "react-pdf";
import "react-pdf/dist/Page/AnnotationLayer.css";
import "react-pdf/dist/Page/TextLayer.css";
import type { CitationAnchor } from "./api";

// react-pdf's worker entry registers PDF.js's in-bundle worker on `window.pdfjsWorker`, which Vite
// resolves and bundles (the default relative `pdf.worker.mjs` URL would 404). It must finish
// loading *before* <Document> calls `pdfjs.getDocument()`, so the viewer gates rendering on it.
let workerReady: Promise<unknown> | null = null;
function ensurePdfWorkerReady(): Promise<unknown> {
  workerReady ??= import("react-pdf/dist/pdf.worker.entry.js").catch((error: unknown) => {
    workerReady = null;
    throw error;
  });
  return workerReady;
}

interface PdfCitationViewerProps {
  pdfUrl: string | null;
  pageCount: number;
  activeAnchor: CitationAnchor | null;
}

export function PdfCitationViewer({ pdfUrl, pageCount, activeAnchor }: PdfCitationViewerProps) {
  const [currentPage, setCurrentPage] = useState(1);
  const [totalPages, setTotalPages] = useState(Math.max(pageCount, 1));
  const [scale, setScale] = useState(1.0);
  const [loadError, setLoadError] = useState<string | null>(null);
  const [workerIsReady, setWorkerIsReady] = useState(false);

  useEffect(() => {
    let cancelled = false;
    ensurePdfWorkerReady()
      .then(() => {
        if (!cancelled) {
          setWorkerIsReady(true);
        }
      })
      .catch((error: unknown) => {
        if (!cancelled) {
          setLoadError(error instanceof Error ? error.message : "PDF worker failed to load.");
        }
      });
    return () => {
      cancelled = true;
    };
  }, []);

  useEffect(() => {
    setTotalPages(Math.max(pageCount, 1));
  }, [pageCount]);

  useEffect(() => {
    if (activeAnchor) {
      setCurrentPage(activeAnchor.page_number);
    }
  }, [activeAnchor]);

  const showAnchor = activeAnchor !== null && activeAnchor.page_number === currentPage;
  const [x0, y0, x1, y1] = activeAnchor?.bbox_coords ?? [0, 0, 1, 1];
  const isFallback = activeAnchor?.bbox_precision === "page_fallback";

  return (
    <section className="flex h-full flex-col rounded-xl border border-slate-800 bg-slate-900/80 p-4">
      <div className="flex flex-wrap items-center justify-between gap-2 border-b border-slate-800 pb-3">
        <h3 className="text-sm font-semibold uppercase tracking-wider text-slate-300">
          Source PDF & Citation Overlay
        </h3>

        <div className="flex items-center gap-2 text-xs">
          <button
            type="button"
            disabled={currentPage <= 1}
            onClick={() => setCurrentPage((page) => Math.max(page - 1, 1))}
            className="rounded border border-slate-700 px-2 py-1 text-slate-200 hover:bg-slate-800 disabled:opacity-40"
          >
            Prev
          </button>
          <span className="font-mono text-slate-300">
            Page {currentPage} / {totalPages}
          </span>
          <button
            type="button"
            disabled={currentPage >= totalPages}
            onClick={() => setCurrentPage((page) => Math.min(page + 1, totalPages))}
            className="rounded border border-slate-700 px-2 py-1 text-slate-200 hover:bg-slate-800 disabled:opacity-40"
          >
            Next
          </button>

          <button
            type="button"
            onClick={() => setScale((value) => Math.max(0.7, Number((value - 0.15).toFixed(2))))}
            className="ml-2 rounded border border-slate-700 px-2 py-1 text-slate-200 hover:bg-slate-800"
          >
            -
          </button>
          <span className="font-mono text-slate-400">{Math.round(scale * 100)}%</span>
          <button
            type="button"
            onClick={() => setScale((value) => Math.min(1.6, Number((value + 0.15).toFixed(2))))}
            className="rounded border border-slate-700 px-2 py-1 text-slate-200 hover:bg-slate-800"
          >
            +
          </button>
        </div>
      </div>

      <div className="mt-3 flex min-h-[420px] flex-1 items-start justify-center overflow-auto rounded-lg bg-slate-950 p-4">
        {pdfUrl === null ? (
          <p className="self-center text-sm text-slate-500">
            Upload a FII Relatório Gerencial PDF to preview pages and bounding-box citations.
          </p>
        ) : !workerIsReady ? (
          <p className="self-center text-sm text-slate-400">
            {loadError ? `PDF load error: ${loadError}` : "Preparing PDF viewer..."}
          </p>
        ) : (
          <div className="relative inline-block shadow-xl">
            <Document
              file={pdfUrl}
              suspense={false}
              onLoadSuccess={({ numPages }) => {
                setLoadError(null);
                setTotalPages(numPages);
              }}
              onLoadError={(err) => setLoadError(err.message)}
              loading={<p className="p-6 text-sm text-slate-400">Loading PDF...</p>}
            >
              <Page
                pageNumber={currentPage}
                scale={scale}
                renderTextLayer={true}
                renderAnnotationLayer={false}
                suspense={false}
              />
            </Document>

            {showAnchor ? (
              <div
                aria-hidden="true"
                className={`pointer-events-none absolute ${
                  isFallback
                    ? "border-2 border-dashed border-amber-400 bg-amber-400/10"
                    : "border-2 border-emerald-400 bg-emerald-400/20"
                }`}
                style={{
                  left: `${x0 * 100}%`,
                  top: `${y0 * 100}%`,
                  width: `${Math.max((x1 - x0) * 100, 1)}%`,
                  height: `${Math.max((y1 - y0) * 100, 1)}%`,
                }}
              />
            ) : null}

            {loadError ? (
              <p className="mt-2 text-xs text-rose-400">PDF load error: {loadError}</p>
            ) : null}
          </div>
        )}
      </div>
    </section>
  );
}
