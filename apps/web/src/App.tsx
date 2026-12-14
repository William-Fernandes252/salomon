import type { components } from "./api/schema";

type HealthResponse = components["schemas"]["HealthResponse"];

interface AppProps {
  initialHealth?: HealthResponse;
}

export function App({ initialHealth }: AppProps) {
  return (
    <main className="mx-auto flex min-h-screen max-w-4xl flex-col justify-center gap-6 px-6 py-12">
      <header className="space-y-2">
        <p className="text-xs font-semibold uppercase tracking-[0.2em] text-emerald-400">
          Open-Core Research Workbench
        </p>
        <h1 className="text-4xl font-semibold tracking-tight text-white">Salomon</h1>
        <p className="max-w-2xl text-base text-slate-300">
          Models reason, Rust computes, hooks enforce guardrails, and CI verifies.
        </p>
      </header>

      <section className="rounded-xl border border-slate-800 bg-slate-900/70 p-6">
        <h2 className="text-sm font-medium uppercase tracking-wider text-slate-400">
          Workspace Runtime
        </h2>
        <dl className="mt-4 grid grid-cols-1 gap-4 sm:grid-cols-3">
          <div>
            <dt className="text-xs text-slate-400">Deployment Mode</dt>
            <dd className="mt-1 font-mono text-sm text-slate-100">
              {initialHealth?.deployment_mode ?? "self_hosted"}
            </dd>
          </div>
          <div>
            <dt className="text-xs text-slate-400">Edition</dt>
            <dd className="mt-1 font-mono text-sm text-slate-100">
              {initialHealth?.edition ?? "mit"}
            </dd>
          </div>
          <div>
            <dt className="text-xs text-slate-400">Rust Engine</dt>
            <dd className="mt-1 font-mono text-sm text-emerald-300">
              {initialHealth?.engine_version ?? "0.1.0"}
            </dd>
          </div>
        </dl>
      </section>
    </main>
  );
}
