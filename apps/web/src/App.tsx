import { useState } from "react";
import type { components } from "./api/schema";
import { FiiAuditPage } from "./features/fii-audit/FiiAuditPage";
import { RealEstateUnderwritingPage } from "./features/real-estate/RealEstateUnderwritingPage";

type HealthResponse = components["schemas"]["HealthResponse"];
type WorkbenchTab = "fii_audit" | "real_estate";

interface AppProps {
  initialHealth?: HealthResponse;
  initialTab?: WorkbenchTab;
}

export function App({ initialHealth, initialTab = "fii_audit" }: AppProps) {
  const [activeTab, setActiveTab] = useState<WorkbenchTab>(initialTab);

  return (
    <main className="mx-auto flex min-h-screen max-w-7xl flex-col gap-6 px-6 py-8">
      <header className="flex flex-wrap items-end justify-between gap-4 border-b border-slate-800 pb-6">
        <div className="space-y-1.5">
          <p className="text-xs font-semibold uppercase tracking-[0.2em] text-emerald-400">
            Open-Core Research Workbench
          </p>
          <h1 className="text-3xl font-semibold tracking-tight text-white">Salomon</h1>
          <p className="max-w-2xl text-sm text-slate-300">
            Models reason, Rust computes, hooks enforce guardrails, and CI verifies.
          </p>
        </div>

        <dl className="grid grid-cols-3 gap-4 rounded-xl border border-slate-800 bg-slate-900/70 px-4 py-3 text-xs">
          <div>
            <dt className="text-slate-400">Deployment Mode</dt>
            <dd className="mt-0.5 font-mono text-slate-100">
              {initialHealth?.deployment_mode ?? "self_hosted"}
            </dd>
          </div>
          <div>
            <dt className="text-slate-400">Edition</dt>
            <dd className="mt-0.5 font-mono text-slate-100">{initialHealth?.edition ?? "mit"}</dd>
          </div>
          <div>
            <dt className="text-slate-400">Rust Engine</dt>
            <dd className="mt-0.5 font-mono text-emerald-300">
              {initialHealth?.engine_version ?? "0.1.0"}
            </dd>
          </div>
        </dl>
      </header>

      <nav aria-label="Workbench modules" className="flex gap-2 border-b border-slate-800 pb-3">
        <button
          type="button"
          onClick={() => setActiveTab("fii_audit")}
          className={`rounded-lg px-3.5 py-2 text-sm font-medium transition ${
            activeTab === "fii_audit"
              ? "bg-emerald-500/15 text-emerald-300 ring-1 ring-emerald-500/40"
              : "text-slate-400 hover:bg-slate-800/60 hover:text-white"
          }`}
        >
          FII Monthly Audit
        </button>
        <button
          type="button"
          onClick={() => setActiveTab("real_estate")}
          className={`rounded-lg px-3.5 py-2 text-sm font-medium transition ${
            activeTab === "real_estate"
              ? "bg-emerald-500/15 text-emerald-300 ring-1 ring-emerald-500/40"
              : "text-slate-400 hover:bg-slate-800/60 hover:text-white"
          }`}
        >
          Real Estate Underwriting
        </button>
      </nav>

      {activeTab === "fii_audit" ? <FiiAuditPage /> : <RealEstateUnderwritingPage />}
    </main>
  );
}
