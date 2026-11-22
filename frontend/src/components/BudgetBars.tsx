/**
 * Budget bars (T4.5, spec §17.2; T6.3 adds the `uncertain` projection).
 *
 * Spent/reserved/remaining for the run's numeric budget dimensions, with the
 * research-vs-reserve split. `uncertain` (T6.3, §11.5) shows the portion of
 * settled spend whose usage was never confirmed (interrupted requests) — it
 * is informational and does not change the bar math. Non-numeric dimensions
 * (and any unknown ones) are shown in the raw JSON — never dropped. Bars are
 * simple divs (no chart dependency); the fill width is the spent share.
 */
import { budgetBar, BUDGET_DIMENSIONS, type BudgetBar as Bar } from "../lib/controls";

type NumMap = Record<string, unknown>;

function asNum(v: unknown): number {
  return typeof v === "number" && Number.isFinite(v) ? v : 0;
}

function bars(run: { budget: NumMap; spent: NumMap; reserved: NumMap }): Bar[] {
  const keys = Array.from(
    new Set([
      ...BUDGET_DIMENSIONS,
      ...Object.keys(run.budget),
    ]),
  );
  return keys
    .filter((k) => typeof run.budget[k] === "number")
    .map((k) => budgetBar(k, asNum(run.budget[k]), asNum(run.spent?.[k] ?? 0), asNum(run.reserved?.[k] ?? 0)));
}

export function BudgetBars({
  run,
}: {
  run: { budget: NumMap; spent: NumMap; reserved: NumMap; uncertain?: NumMap };
}) {
  const list = bars(run);
  const numericKeys = new Set(list.map((b) => b.key));
  const rest = Object.fromEntries(Object.entries(run.budget).filter(([k]) => !numericKeys.has(k)));
  const uncertain = (k: string): number => asNum(run.uncertain?.[k] ?? 0);
  return (
    <section aria-label="budgets" className="budgets">
      <h2>Budgets</h2>
      {list.length === 0 && <p className="muted">no numeric budgets</p>}
      <ul data-testid="budget-bars">
        {list.map((b) => (
          <li key={b.key} data-testid={`budget-${b.key}`}>
            <span className="budget-label">{b.key}</span>
            <span className="budget-bar" data-pct={b.pct}>
              <span className="budget-fill" style={{ width: `${Math.round(b.pct * 100)}%` }} />
            </span>
            <span className="budget-nums" data-testid={`budget-${b.key}-nums`}>
              spent {b.spent} · reserved {b.reserved} · remaining {b.remaining} / {b.budget}
              {uncertain(b.key) > 0 ? ` · uncertain ${uncertain(b.key)}` : ""}
            </span>
          </li>
        ))}
      </ul>
      {Object.keys(rest).length > 0 && (
        <pre data-testid="budget-raw" className="muted">
          {JSON.stringify(rest, null, 2)}
        </pre>
      )}
    </section>
  );
}
