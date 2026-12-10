import type { CuratedRow, FormState, VenueKey } from "./price";
import { VENUE_LABEL, conversionAvailable } from "./price";

const input = "w-full rounded border border-slate-400 px-2 py-2 focus:outline-none focus:ring-2 focus:ring-sky-600";
const label = "block text-sm font-medium text-slate-700";
const hint = "text-xs text-slate-600";

interface Props {
  form: FormState;
  setForm: (f: FormState) => void;
  curated: CuratedRow[];
  now: string;
  fixedPair?: boolean;
}

export function Form({ form, setForm, curated, now, fixedPair = false }: Props) {
  const instruments = curated.filter((r) => r.record_type === "instrument");
  const get = (k: string) => instruments.find((i) => i.key === k);
  const x = get(form.x);
  const y = get(form.y);
  const set = (patch: Partial<FormState>) => setForm({ ...form, ...patch });
  const setTax = (patch: Partial<FormState["tax"]>) => setForm({ ...form, tax: { ...form.tax, ...patch } });
  const conv = conversionAvailable(form, { curated, quotes: [], now });
  const needSpread = (i: CuratedRow | undefined) => i?.data.instrument_type === "etf" && i.data.median_spread_30d === undefined;
  const t = form.tax;
  const brackets: { rate: string; single_over: string; mfj_over: string }[] = curated.find((r) => r.record_type === "tax_rule")?.data.ordinary_brackets ?? [];

  const picker = (which: "x" | "y", title: string) => {
    const inst = which === "x" ? x : y;
    const venueKey = which === "x" ? "xVenue" : "yVenue";
    return (
      <div>
        <label className={label} htmlFor={`pick-${which}`}>{title}</label>
        <select id={`pick-${which}`} className={input} value={form[which]} disabled={fixedPair} onChange={(e) => set({ [which]: e.target.value } as Partial<FormState>)}>
          {instruments.map((i) => (
            <option key={i.key} value={i.key}>
              {i.key} ({String(i.data.instrument_type).replace("_", " ")}, {i.data.exposure_group})
            </option>
          ))}
        </select>
        {inst?.data.instrument_type === "crypto" && (
          <div className="mt-1">
            <label className={hint} htmlFor={`venue-${which}`}>{which === "x" ? "Held on" : "Will be held on"}</label>
            <select id={`venue-${which}`} className={input} value={form[venueKey]} onChange={(e) => set({ [venueKey]: e.target.value } as Partial<FormState>)}>
              {(Object.keys(VENUE_LABEL) as VenueKey[]).map((v) => (
                <option key={v} value={v}>{VENUE_LABEL[v]}</option>
              ))}
            </select>
            <p className={hint}>Priced at the lowest fee tier, as a market (taker) order.</p>
          </div>
        )}
        {inst?.data.eligibility === "qualified_purchasers" && (
          <p className="mt-1 text-xs text-amber-700">Limited to qualified purchasers; minimum {String(inst.data.minimum_investment)} dollars.</p>
        )}
      </div>
    );
  };

  return (
    <form className="space-y-4" onSubmit={(e) => e.preventDefault()}>
      <div className="grid gap-4 sm:grid-cols-2">
        {picker("x", "From (X)")}
        {picker("y", "To (Y)")}
      </div>
      {x && y && x.data.exposure_group !== y.data.exposure_group && (
        <p className="rounded bg-amber-50 p-2 text-sm text-amber-800">
          Different exposure: {x.key} is {x.data.exposure_group}; {y.key} is {y.data.exposure_group}. The fee comparison still runs, but the two holdings are not the same thing.
        </p>
      )}
      <div className="grid gap-4 sm:grid-cols-2">
        <div>
          <label className={label} htmlFor="amount">Amount switched (USD)</label>
          <input id="amount" inputMode="decimal" className={input} value={form.amount} onChange={(e) => set({ amount: e.target.value })} />
        </div>
        <div>
          <label className={label} htmlFor="years">Plan to hold Y for {form.holdingYears || "?"} {Number(form.holdingYears) === 1 ? "year" : "years"}</label>
          <input id="years" type="range" min="0.25" max="30" step="0.25" className="w-full" value={form.holdingYears || "1"} onChange={(e) => set({ holdingYears: e.target.value })} />
        </div>
      </div>

      <details className="rounded border border-slate-200 p-3">
        <summary className="cursor-pointer text-sm font-medium">Costs I can adjust</summary>
        <div className="mt-3 grid gap-3 sm:grid-cols-2">
          <div>
            <label className={label} htmlFor="commission">Brokerage commission per trade (USD)</label>
            <input id="commission" inputMode="decimal" className={input} value={form.commissionUsd} onChange={(e) => set({ commissionUsd: e.target.value })} />
            <p className={hint}>Applies to ETFs. Assumed 0; change it if your broker charges.</p>
          </div>
          {x?.data.instrument_type === "crypto" && (
            <label className="flex items-start gap-2 text-sm sm:col-span-2">
              <input type="checkbox" className="mt-1" checked={Boolean(form.wire)} onChange={(e) => set({ wire: e.target.checked })} />
              <span>Move the cash out of the exchange by wire instead of ACH (ACH is free at all three venues; a wire has a flat fee).</span>
            </label>
          )}
          {needSpread(x) && (
            <div>
              <label className={label} htmlFor="spread-x">Bid-ask spread of {x?.key} (percent)</label>
              <input id="spread-x" inputMode="decimal" className={input} value={form.spreadX} placeholder="from your broker's quote" onChange={(e) => set({ spreadX: e.target.value })} />
              <p className={hint}>Not in our data yet. Without it the receipt stays incomplete.</p>
            </div>
          )}
          {needSpread(y) && (
            <div>
              <label className={label} htmlFor="spread-y">Bid-ask spread of {y?.key} (percent)</label>
              <input id="spread-y" inputMode="decimal" className={input} value={form.spreadY} placeholder="from your broker's quote" onChange={(e) => set({ spreadY: e.target.value })} />
              <p className={hint}>Not in our data yet. Without it the receipt stays incomplete.</p>
            </div>
          )}
        </div>
      </details>

      {conv && (
        <label className="flex items-start gap-2 text-sm">
          <input type="checkbox" className="mt-1" checked={form.useConversion} onChange={(e) => set({ useConversion: e.target.checked })} />
          <span>
            Use the fund company's tax-free share-class conversion ({x?.key} to {y?.key}). Nothing is sold, so there is no tax or trading cost. Check eligibility with the provider.
          </span>
        </label>
      )}

      {!(form.useConversion && conv) && (
        <fieldset className="rounded border border-slate-200 p-3">
          <legend className="px-1 text-sm font-medium">Refine with tax (optional)</legend>
          <label className="flex items-center gap-2 text-sm">
            <input type="checkbox" checked={t.enabled} onChange={(e) => setTax({ enabled: e.target.checked })} />
            Include tax in the receipt (US, federal estimate)
          </label>
          {t.enabled && (
            <div className="mt-3 grid gap-3 sm:grid-cols-2">
              <div>
                <label className={label} htmlFor="acct">Account</label>
                <select id="acct" className={input} value={t.account} onChange={(e) => setTax({ account: e.target.value as FormState["tax"]["account"] })}>
                  <option value="taxable">Taxable</option>
                  <option value="advantaged">Tax-advantaged (IRA, 401k, HSA)</option>
                  <option value="non_us">Not a US taxpayer (no estimate)</option>
                </select>
              </div>
              {t.account === "taxable" && (
                <>
                  <div>
                    <label className={label} htmlFor="basis">Cost basis (USD)</label>
                    <input id="basis" className={input} value={t.basis} placeholder="or type: unknown" onChange={(e) => setTax({ basis: e.target.value.trim().toLowerCase() === "unknown" ? "unknown" : e.target.value })} />
                    <p className={hint}>Unknown gives a range from no gain to a basis of zero.</p>
                  </div>
                  <div>
                    <label className={label} htmlFor="term">Held X for</label>
                    <select id="term" className={input} value={t.term} onChange={(e) => setTax({ term: e.target.value as "short" | "long" })}>
                      <option value="long">More than one year (long-term)</option>
                      <option value="short">One year or less (short-term)</option>
                    </select>
                  </div>
                  {t.term === "long" ? (
                    <div>
                      <label className={label} htmlFor="ltr">Your long-term capital gains rate</label>
                      <select id="ltr" className={input} value={t.longTermRate} onChange={(e) => setTax({ longTermRate: e.target.value as "0" | "15" | "20" })}>
                        <option value="0">0%</option>
                        <option value="15">15%</option>
                        <option value="20">20%</option>
                      </select>
                      <p className={hint}>2026 thresholds are in the tax box below. A gain that straddles two bands is not split.</p>
                    </div>
                  ) : (
                    <div>
                      <label className={label} htmlFor="str">Your marginal ordinary income rate</label>
                      <select id="str" className={input} value={t.shortTermRate} onChange={(e) => setTax({ shortTermRate: e.target.value })}>
                        <option value="">Choose your bracket</option>
                        {brackets.map((b) => (
                          <option key={b.rate} value={b.rate}>
                            {b.rate}% (taxable income over ${Number(b.single_over).toLocaleString("en-US")} single, ${Number(b.mfj_over).toLocaleString("en-US")} joint)
                          </option>
                        ))}
                      </select>
                      <p className={hint}>Short-term gains are taxed as ordinary income, on top of your other income. 2026 brackets, IRS Rev. Proc. 2025-32. Pick the bracket your gain would mostly fall in.</p>
                    </div>
                  )}
                  <label className="flex items-center gap-2 text-sm">
                    <input type="checkbox" checked={t.niit} onChange={(e) => setTax({ niit: e.target.checked })} />
                    Add the 3.8% net investment income tax
                  </label>
                  <div>
                    <label className={label} htmlFor="state">State tax rate (percent, optional)</label>
                    <input id="state" inputMode="decimal" className={input} value={t.stateRate} onChange={(e) => setTax({ stateRate: e.target.value })} />
                    <p className={hint}>Blank means federal only, and the receipt says so.</p>
                  </div>
                  <div>
                    <label className={label} htmlFor="loss">If there is a loss, can you use it?</label>
                    <select id="loss" className={input} value={t.lossUsable} onChange={(e) => setTax({ lossUsable: e.target.value as "yes" | "no" | "unsure" })}>
                      <option value="yes">Yes</option>
                      <option value="no">No</option>
                      <option value="unsure">Not sure (show a range)</option>
                    </select>
                  </div>
                  <div>
                    <label className={label} htmlFor="g">Assumed growth for the deferral line (percent a year, optional)</label>
                    <input id="g" inputMode="decimal" className={input} value={t.deferralGrowth} placeholder="blank = not shown" onChange={(e) => setTax({ deferralGrowth: e.target.value })} />
                    <p className={hint}>An assumption you choose, not a forecast.</p>
                  </div>
                </>
              )}
            </div>
          )}
        </fieldset>
      )}
    </form>
  );
}
