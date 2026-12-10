import type { ReceiptLine, Verdict } from "./types";

const usd = (v?: string | null) => {
  if (v == null) return "n/a";
  const n = Number(v);
  const body = Math.abs(n).toLocaleString("en-US", { minimumFractionDigits: 2, maximumFractionDigits: 2 });
  return `${n < 0 ? "-" : ""}$${body}`;
};

const LABEL: Record<string, string> = {
  PAYS_BACK: "Pays back",
  NOT_WITHIN_HORIZON: "Not within your plan",
  NEVER: "Never pays back",
  DEPENDS: "Depends",
  INCOMPLETE: "Incomplete",
};
const TONE: Record<string, string> = {
  PAYS_BACK: "bg-emerald-50 border-emerald-300 text-emerald-900",
  NOT_WITHIN_HORIZON: "bg-amber-50 border-amber-300 text-amber-900",
  NEVER: "bg-rose-50 border-rose-300 text-rose-900",
  DEPENDS: "bg-sky-50 border-sky-300 text-sky-900",
  INCOMPLETE: "bg-slate-50 border-slate-300 text-slate-800",
};

const FLAG_TEXT: Record<string, string> = {
  TAX_DOMINANT: "Tax is more than half of the total cost.",
  SIZE: "Large order relative to daily volume: real costs may be higher.",
  ESTIMATE: "At least one figure is an estimate or older than a minute.",
  STALE_CURATED: "At least one reference figure was last reviewed over 35 days ago.",
  WAIVER_ENDS: "A fee waiver ends within your plan.",
  WASH_SALE_RISK: "A loss on a near-identical holding may fall under wash-sale rules.",
  LOSS_USABLE_ASSUMED: "Assumes you can use a loss.",
  LOSS_USABILITY_ASSUMED: "Assumes you can use a loss.",
  DEFERRAL_FLIPS: "The answer changes if the tax you defer is counted.",
  ELIGIBILITY: "Y has purchase limits (qualified purchasers or a high minimum). Check you can buy it.",
  UNPRICED: "Some costs are not priced. See the list below.",
};

function SourceCell({ l }: { l: ReceiptLine }) {
  return (
    <span className="text-xs text-slate-600">
      {l.source?.url ? (
        <a className="underline" href={l.source.url} target="_blank" rel="noreferrer">{l.source.name}</a>
      ) : (
        l.source?.name ?? l.kind
      )}
      {" · "}
      {l.asOf ? l.asOf.slice(0, 19).replace("T", " ") : "no date"}
      {l.stale && <span className="ml-1 rounded bg-amber-100 px-1 text-amber-800">stale</span>}
    </span>
  );
}

function Row({ l }: { l: ReceiptLine }) {
  const amount =
    l.state === "value" || l.state === "zero" ? usd(l.value) : l.state === "unknown" ? "unknown" : l.range ? `${usd(l.range[0])} to ${usd(l.range[1])}` : "n/a";
  return (
    <li className="border-b border-slate-100 py-2">
      <div className="flex justify-between gap-3">
        <span className="font-medium">{l.id} · {l.label}</span>
        <span className="tabular-nums">{amount}</span>
      </div>
      <div className="text-xs text-slate-600">{l.state === "na" ? l.reason : l.kind === "fetched" && l.state !== "unknown" ? "Measured from the live order book at your size" : l.kind === "user" && l.state !== "unknown" && /fixed|Amount is 0/.test(l.formula) ? "Entered by you" : l.state === "zero" ? l.reason ?? l.formula : l.kind === "curated" && /fixed/.test(l.formula) ? "Flat fee from the venue's published schedule" : l.formula}</div>
      {(l.state === "value" || l.state === "zero") && <SourceCell l={l} />}
    </li>
  );
}

export function Receipt({ v, unpriced, taxRate }: { v: Verdict; unpriced: string[]; taxRate: { base: string; niit: string; state: string; total: string } | null }) {
  const cls = v.class ?? "INCOMPLETE";
  return (
    <section aria-live="polite" className="space-y-4">
      <div className={`rounded border p-4 ${TONE[cls]}`}>
        <div className="text-xs uppercase tracking-wide">Rule-based result, not advice</div>
        <h2 className="text-xl font-semibold">{LABEL[cls]}</h2>
        <p className="mt-1">{v.headline}</p>
        <p className="mt-1 text-sm">{v.reason}</p>
        {v.range && (
          <p className="mt-2 text-sm">
            Range: cost {usd(v.range.low.C)} to {usd(v.range.high.C)}. Because: {v.range.causes.join("; ")}.
          </p>
        )}
        {v.rulesFired.length > 0 && (
          <details className="mt-2 text-sm">
            <summary className="cursor-pointer">Rules fired</summary>
            <ul className="mt-1 list-disc pl-5">
              {v.rulesFired.map((r, i) => (
                <li key={`${r.rule}-${i}`}>
                  <span className="font-medium">{r.rule}</span>: {r.detail}
                  {Object.keys(r.values).length > 0 && <span className="text-xs"> ({Object.entries(r.values).map(([k, val]) => `${k} = ${val}`).join(", ")})</span>}
                </li>
              ))}
            </ul>
          </details>
        )}
        {v.missing.length > 0 && <p className="mt-2 text-sm">Missing: {v.needs.join("; ") || v.missing.join(", ")}.</p>}
      </div>

      {v.C !== null && (
        <dl className="grid grid-cols-2 gap-3 text-sm sm:grid-cols-4">
          <div><dt className="text-slate-600">Cost to switch (C)</dt><dd className="text-lg font-semibold tabular-nums">{usd(v.C)}</dd></div>
          <div><dt className="text-slate-600">Saving per year (S)</dt><dd className="text-lg font-semibold tabular-nums">{usd(v.S)}</dd></div>
          <div><dt className="text-slate-600">Payback</dt><dd className="text-lg font-semibold">{v.tStarYears ? `${v.tStarYears} years` : "none"}</dd></div>
          <div><dt className="text-slate-600">Net over your plan</dt><dd className="text-lg font-semibold tabular-nums">{usd(v.N)}</dd></div>
        </dl>
      )}

      {v.flags.length > 0 && (
        <ul className="space-y-1 text-sm">
          {v.flags.map((f) => (
            <li key={f} className="rounded bg-slate-100 px-2 py-1">{FLAG_TEXT[f] ?? f}</li>
          ))}
        </ul>
      )}

      <div>
        <h3 className="mb-1 font-medium">Receipt</h3>
        <ul>{v.lines.map((l) => <Row key={l.id} l={l} />)}</ul>
        {taxRate && (
          <p className="mt-2 text-xs text-slate-600">
            Combined tax rate {(Number(taxRate.total) * 100).toFixed(1)}% = base {(Number(taxRate.base) * 100).toFixed(1)}% + net investment income {(Number(taxRate.niit) * 100).toFixed(1)}% + state {(Number(taxRate.state) * 100).toFixed(1)}%.
          </p>
        )}
      </div>

      {v.derived.length > 0 && (
        <details>
          <summary className="cursor-pointer text-sm font-medium">How the totals are built</summary>
          <ul className="mt-2">{v.derived.map((l) => <Row key={l.id} l={l} />)}</ul>
        </details>
      )}

      <div className="text-sm">
        <h3 className="font-medium">Not priced</h3>
        <ul className="list-disc pl-5 text-slate-600">{unpriced.map((u) => <li key={u}>{u}</li>)}</ul>
      </div>
    </section>
  );
}
