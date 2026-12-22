import type { SensitivityGrid } from "./api";

interface SensitivityGridPanelProps {
  grid: SensitivityGrid;
  onChangeAxes: (
    xAxis: "vacancy_pct" | "interest_rate_annual_pct",
    yAxis: "appreciation_annual_pct",
  ) => void;
}

const AXIS_LABELS: Record<SensitivityGrid["x_axis"], string> = {
  vacancy_pct: "Vacancy %",
  appreciation_annual_pct: "Nominal Appreciation %",
  interest_rate_annual_pct: "Financing Rate %",
};

function cellTone(spreadRaw: string | null | undefined, status: string): string {
  if (status !== "converged" || spreadRaw === null || spreadRaw === undefined) {
    return "bg-rose-950/60 text-rose-300 border-rose-800/50";
  }
  const spread = Number(spreadRaw);
  if (spread >= 2) {
    return "bg-emerald-900/60 text-emerald-200 border-emerald-700/60";
  }
  if (spread > 0) {
    return "bg-emerald-950/60 text-emerald-300 border-emerald-800/50";
  }
  if (spread > -2) {
    return "bg-amber-950/50 text-amber-200 border-amber-800/50";
  }
  return "bg-rose-950/50 text-rose-200 border-rose-800/50";
}

export function SensitivityGridPanel({ grid, onChangeAxes }: SensitivityGridPanelProps) {
  return (
    <section className="space-y-4 rounded-xl border border-slate-800 bg-slate-900/60 p-5">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h3 className="text-base font-semibold text-white">2D Sensitivity Stress Test</h3>
          <p className="text-xs text-slate-400">
            Cells display Real Spread vs. Tesouro IPCA+ (pp) computed deterministically in Rust.
          </p>
        </div>

        <div className="flex items-center gap-2 text-xs">
          <button
            type="button"
            onClick={() => onChangeAxes("vacancy_pct", "appreciation_annual_pct")}
            className={`rounded border px-2.5 py-1 ${
              grid.x_axis === "vacancy_pct"
                ? "border-emerald-500/60 bg-emerald-500/15 text-emerald-200"
                : "border-slate-700 bg-slate-950 text-slate-300 hover:bg-slate-800"
            }`}
          >
            Vacancy × Appreciation
          </button>
          <button
            type="button"
            onClick={() => onChangeAxes("interest_rate_annual_pct", "appreciation_annual_pct")}
            className={`rounded border px-2.5 py-1 ${
              grid.x_axis === "interest_rate_annual_pct"
                ? "border-emerald-500/60 bg-emerald-500/15 text-emerald-200"
                : "border-slate-700 bg-slate-950 text-slate-300 hover:bg-slate-800"
            }`}
          >
            Rate × Appreciation
          </button>
        </div>
      </div>

      <div className="overflow-x-auto">
        <table className="w-full border-separate border-spacing-1 text-center text-xs">
          <thead>
            <tr className="text-[11px] text-slate-400">
              <th className="p-2 text-left">
                {AXIS_LABELS[grid.y_axis]} ↓ / {AXIS_LABELS[grid.x_axis]} →
              </th>
              {grid.x_values.map((x) => (
                <th key={x} className="p-2 font-mono">
                  {Number(x).toFixed(1)}%
                </th>
              ))}
            </tr>
          </thead>
          <tbody>
            {grid.y_values.map((y) => (
              <tr key={y}>
                <th className="p-2 text-left font-mono text-slate-300">{Number(y).toFixed(1)}%</th>
                {grid.x_values.map((x) => {
                  const cell = grid.cells.find((c) => c.x_value === x && c.y_value === y);
                  if (!cell) {
                    return (
                      <td key={`${x}-${y}`} className="p-2 text-slate-500">
                        —
                      </td>
                    );
                  }
                  const label =
                    cell.irr_status === "converged" &&
                    cell.real_spread_vs_tesouro_pct !== null &&
                    cell.real_spread_vs_tesouro_pct !== undefined
                      ? `${Number(cell.real_spread_vs_tesouro_pct).toFixed(2)} pp`
                      : "underwater";
                  return (
                    <td
                      key={`${x}-${y}`}
                      className={`rounded border p-2 font-mono ${cellTone(
                        cell.real_spread_vs_tesouro_pct,
                        cell.irr_status,
                      )}`}
                    >
                      {label}
                    </td>
                  );
                })}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </section>
  );
}
