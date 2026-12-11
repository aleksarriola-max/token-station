import { CONFIG } from "./config.js";
import { classify, paybackMonthsExact, paybackYears, type BasicClass } from "./classify.js";
import { D, cents, dec, money, pct, plain, usd, type Dec } from "./money.js";
import type {
  BuyId,
  ContextInput,
  DeferralView,
  Flag,
  LineKind,
  LineMeta,
  LineSpec,
  ReceiptLine,
  RuleFired,
  SellId,
  SwitchInput,
  Totals,
  Verdict,
  VerdictClass,
} from "./types.js";

const SELL_LABELS: Record<SellId, string> = {
  X1: "Sell commission",
  X2: "Redemption or exit fee",
  X3: "Sale spread",
  X4: "Sale slippage",
  X5: "Transfer out",
  X6: "Off-ramp and bank transfer",
};
const BUY_LABELS: Record<BuyId, string> = {
  Y1: "Buy commission",
  Y2: "Buy spread",
  Y3: "Buy slippage",
  Y4: "Transfer in",
  Y5: "Purchase or load fee",
};
const SELL_IDS = Object.keys(SELL_LABELS) as SellId[];
const BUY_IDS = Object.keys(BUY_LABELS) as BuyId[];

interface Scenario {
  lines: ReceiptLine[]; // X1..X6, Y1..Y5, T
  derived: ReceiptLine[]; // P, CASH_Y, V_Y, C, S
  A: Dec;
  P: Dec;
  T: Dec;
  G: Dec | null;
  cashY: Dec;
  VY: Dec;
  C: Dec;
  S: Dec;
  missing: string[];
  ranged: Set<string>;
  anyStale: boolean;
  anyEstimated: boolean;
}

const daysBetween = (laterIso: string, earlierIso: string): number =>
  (new Date(laterIso).getTime() - new Date(earlierIso).getTime()) / 86_400_000;

function isStale(spec: { kind?: LineKind; asOf?: string; stale?: boolean } | undefined, now?: string): boolean {
  if (!spec) return false;
  if (spec.stale) return true;
  if (spec.kind === "curated" && spec.asOf && now) {
    return daysBetween(now, spec.asOf) > CONFIG.STALE_CURATED_DAYS;
  }
  return false;
}

function valueLine(
  base: Omit<ReceiptLine, "state" | "value" | "reason">,
  amount: Dec,
  zeroReason: string,
): ReceiptLine {
  const v = cents(amount);
  return v.isZero()
    ? { ...base, state: "zero", value: "0.00", reason: zeroReason }
    : { ...base, state: "value", value: money(v) };
}

function resolveCostLine(
  id: string,
  label: string,
  spec: LineSpec | undefined,
  baseAmount: Dec,
  baseName: string,
  side: 0 | 1,
  now: string | undefined,
  out: Scenario,
): void {
  const asOfDefault = now ?? "";
  const kind: LineKind = spec?.kind ?? "user";
  const common = {
    id,
    label,
    kind,
    ...(spec?.source ? { source: spec.source } : {}),
    asOf: spec?.asOf ?? asOfDefault,
  };
  const stale = isStale(spec, now);
  const withStale = <T extends ReceiptLine>(l: T): T => (stale ? { ...l, stale: true } : l);
  if (stale) out.anyStale = true;
  if (spec?.kind === "estimated") out.anyEstimated = true;

  if (!spec) {
    out.lines.push({
      ...common,
      state: "na",
      formula: "Not applicable to this switch",
      inputs: {},
      reason: "Not applicable to this switch",
    });
    return;
  }
  if (spec.state === "na") {
    out.lines.push({ ...common, state: "na", formula: spec.reason, inputs: {}, reason: spec.reason });
    return;
  }
  if (spec.state === "unknown") {
    const range = spec.rateRange ?? spec.usdRange;
    if (!range) {
      out.missing.push(id);
      out.lines.push(
        withStale({ ...common, state: "unknown", formula: "Required input is unavailable", inputs: {} }),
      );
      return;
    }
    out.ranged.add(`${id} ${label.toLowerCase()}`);
    out.anyEstimated = true;
    const pick = dec(range[side], `${id} range end`);
    if (spec.rateRange) {
      const amount = baseAmount.mul(pick);
      out.lines.push(
        withStale(
          valueLine(
            {
              ...common,
              kind: "estimated",
              formula: `${plain(baseAmount)} × ${pct(pick)} (range end)`,
              inputs: { [baseName]: money(baseAmount), rate: pct(pick) },
            },
            amount,
            "Range end is 0",
          ),
        ),
      );
    } else {
      out.lines.push(
        withStale(
          valueLine(
            { ...common, kind: "estimated", formula: `${plain(pick)} (range end)`, inputs: { usd: money(pick) } },
            pick,
            "Range end is 0",
          ),
        ),
      );
    }
    return;
  }
  // state value
  const hasRate = spec.rate !== undefined;
  const hasUsd = spec.usd !== undefined;
  if (hasRate === hasUsd) throw new Error(`${id}: give exactly one of rate or usd`);
  if (hasRate) {
    const rate = dec(spec.rate as string, `${id} rate`);
    if (rate.isNegative()) throw new Error(`${id}: rate cannot be negative`);
    out.lines.push(
      withStale(
        valueLine(
          {
            ...common,
            formula: `${plain(baseAmount)} × ${pct(rate)}`,
            inputs: { [baseName]: money(baseAmount), rate: pct(rate) },
          },
          baseAmount.mul(rate),
          "Rate is 0",
        ),
      ),
    );
  } else {
    const usdAmt = dec(spec.usd as string, `${id} amount`);
    if (usdAmt.isNegative()) throw new Error(`${id}: amount cannot be negative`);
    out.lines.push(
      withStale(
        valueLine(
          { ...common, formula: `${plain(usdAmt)} fixed`, inputs: { usd: money(usdAmt) } },
          usdAmt,
          "Amount is 0",
        ),
      ),
    );
  }
}

function sumCostLines(lines: ReceiptLine[]): Dec {
  return lines.reduce<Dec>(
    (acc, l) => (l.state === "value" || l.state === "zero" ? acc.plus(new D(l.value as string)) : acc),
    new D(0),
  );
}

function derivedLine(id: string, label: string, v: Dec, formula: string, inputs: Record<string, string>, asOf: string): ReceiptLine {
  const c = cents(v);
  return {
    id,
    label,
    state: c.isZero() ? "zero" : "value",
    value: money(c),
    formula,
    inputs,
    kind: "derived",
    asOf,
    ...(c.isZero() ? { reason: "Computes to 0" } : {}),
  };
}

function runScenario(input: SwitchInput, side: 0 | 1): Scenario {
  const ctx: ContextInput = input.context ?? {};
  const now = ctx.now;
  const asOfDefault = now ?? "";
  const A = dec(input.amount, "amount");
  if (!A.gt(0)) throw new Error("amount must be greater than 0");
  const out: Scenario = {
    lines: [],
    derived: [],
    A,
    P: A,
    T: new D(0),
    G: null,
    cashY: A,
    VY: A,
    C: new D(0),
    S: new D(0),
    missing: [],
    ranged: new Set(),
    anyStale: false,
    anyEstimated: false,
  };

  // Sale side.
  for (const id of SELL_IDS) {
    resolveCostLine(id, SELL_LABELS[id], input.sell?.[id], A, "A", side, now, out);
  }
  const cSell = sumCostLines(out.lines);
  const P = A.minus(cSell);
  out.P = P;

  // Tax.
  const tax = input.tax;
  let T = new D(0);
  let taxLine: ReceiptLine;
  const taxCommon = { id: "T", label: "Tax", kind: "user" as LineKind, asOf: asOfDefault };
  if (tax.account === "advantaged") {
    taxLine = {
      ...taxCommon,
      state: "zero",
      value: "0.00",
      formula: "Tax-advantaged account: no tax on a switch inside it",
      inputs: {},
      reason: "Tax-advantaged account (IRA, 401k, HSA)",
    };
  } else if (tax.account === "conversion") {
    taxLine = {
      ...taxCommon,
      kind: "curated",
      state: "zero",
      value: "0.00",
      formula: "Tax-free share-class conversion: nothing is sold",
      inputs: {},
      reason: "Tax-free conversion at the fund company. Confirm eligibility with the provider.",
    };
  } else if (tax.account === "skipped") {
    taxLine = {
      ...taxCommon,
      state: "na",
      formula: "Tax not entered",
      inputs: {},
      reason: "Tax not entered yet: this receipt shows fees only",
    };
  } else if (tax.account === "non_us") {
    taxLine = {
      ...taxCommon,
      state: "na",
      formula: "No tax estimate for non-US holders",
      inputs: {},
      reason: "The tax estimate does not apply to non-US holders",
    };
  } else if (tax.basis === undefined || tax.rate === undefined) {
    out.missing.push("T");
    taxLine = { ...taxCommon, state: "unknown", formula: "Needs cost basis and a tax rate", inputs: {} };
  } else {
    const rate = dec(tax.rate, "tax rate");
    if (rate.isNegative() || rate.gt(1)) throw new Error("tax rate must be between 0 and 1");
    let B: Dec;
    if (tax.basis === "unknown") {
      out.ranged.add("cost basis");
      out.anyEstimated = true;
      B = side === 0 ? P : new D(0); // low end: no gain; high end: basis of zero
    } else {
      B = dec(tax.basis, "cost basis");
      if (B.isNegative()) throw new Error("cost basis cannot be negative");
    }
    const G = P.minus(B);
    out.G = G;
    const inputs = { P: money(P), basis: money(B), rate: pct(rate) };
    const formula = `(${plain(P)} − ${plain(B)}) × ${pct(rate)}`;
    const est: LineKind = tax.basis === "unknown" ? "estimated" : "user";
    if (G.isZero()) {
      taxLine = { ...taxCommon, kind: est, state: "zero", value: "0.00", formula, inputs, reason: "No gain, so no tax" };
    } else if (G.gt(0)) {
      T = cents(G.mul(rate));
      taxLine = valueLine({ ...taxCommon, kind: est, formula, inputs }, T, "Tax rounds to 0");
    } else {
      // A loss.
      const usable = tax.lossUsable ?? "unsure";
      let useIt: boolean;
      if (usable === "yes") useIt = true;
      else if (usable === "no") useIt = false;
      else {
        out.ranged.add("loss usability");
        out.anyEstimated = true;
        useIt = side === 0; // low end: the loss is used; high end: it is not
      }
      if (useIt) {
        T = cents(G.mul(rate));
        taxLine = valueLine(
          { ...taxCommon, kind: usable === "unsure" ? "estimated" : "user", formula, inputs },
          T,
          "Loss benefit rounds to 0",
        );
      } else {
        T = new D(0);
        taxLine = {
          ...taxCommon,
          kind: usable === "unsure" ? "estimated" : "user",
          state: "zero",
          value: "0.00",
          formula,
          inputs,
          reason: "Loss not usable against other gains or income",
        };
      }
    }
  }
  out.T = T;

  // Cash for Y: proceeds less tax paid from proceeds. A usable loss is a saving, not invested.
  const cashY = P.minus(T.gt(0) ? T : new D(0));
  out.cashY = cashY;

  // Buy side.
  const buyStart = out.lines.length;
  for (const id of BUY_IDS) {
    resolveCostLine(id, BUY_LABELS[id], input.buy?.[id], cashY, "cash_for_Y", side, now, out);
  }
  const buyLines = out.lines.slice(buyStart);
  const entry = sumCostLines(buyLines);
  const VY = cashY.minus(entry);
  out.VY = VY;

  out.lines.push(taxLine);
  const C = sumCostLines(out.lines);
  out.C = C;

  const annualFee = (side: 'X' | 'Y', base: Dec) => {
    const tier = input.feeTiers?.[side];
    if (!tier) return { annual: base.mul(VY), effective: base, formula: `${pct(base)} × ${plain(VY)}` };
    const threshold = dec(tier.thresholdUsd, "annual fee threshold");
    const above = dec(tier.rateAbove, "annual fee above threshold");
    const excess = D.max(0, VY.minus(threshold));
    const first = VY.minus(excess);
    const annual = base.mul(first).plus(above.mul(excess));
    return { annual, effective: VY.gt(0) ? annual.div(VY) : base,
      formula: `(${pct(base)} × ${plain(first)} + ${pct(above)} × ${plain(excess)})` };
  };
  const feeX = annualFee('X', dec(input.fX, "fX"));
  const feeY = annualFee('Y', dec(input.fY, "fY"));
  const S = cents(feeX.annual.minus(feeY.annual));
  out.S = S;

  const rateLine = (id: string, label: string, rate: Dec, meta: (LineMeta & { label?: string }) | undefined): ReceiptLine => {
    const stale = isStale(meta, now);
    if (stale) out.anyStale = true;
    return {
      id,
      label: meta?.label ?? label,
      state: rate.isZero() ? "zero" : "value",
      formula: `${pct(rate)} a year`,
      inputs: { rate: pct(rate) },
      kind: meta?.kind ?? "user",
      ...(meta?.source ? { source: meta.source } : {}),
      asOf: meta?.asOf ?? asOfDefault,
      ...(stale ? { stale: true } : {}),
      ...(rate.isZero() ? { reason: "Real zero: no annual fee on this holding" } : {}),
    };
  };
  const rateLines = [
    rateLine("F_X", "Annual holding cost of X", feeX.effective, input.feeMeta?.fX),
    rateLine("F_Y", "Annual holding cost of Y", feeY.effective, input.feeMeta?.fY),
  ];

  out.derived = [
    derivedLine("P", "Net proceeds", P, `${plain(A)} − ${plain(cSell)} (sale costs X1 to X6)`, { A: money(A), sale_costs: money(cSell) }, asOfDefault),
    derivedLine("CASH_Y", "Cash for Y", cashY, `${plain(P)} − ${plain(T.gt(0) ? T : 0)} (tax paid from proceeds)`, { P: money(P), tax_paid: money(T.gt(0) ? T : 0) }, asOfDefault),
    derivedLine("V_Y", "Invested in Y", VY, `${plain(cashY)} − ${plain(entry)} (entry costs Y1 to Y5)`, { cash_for_Y: money(cashY), entry_costs: money(entry) }, asOfDefault),
    derivedLine("C", "Total switch cost", C, "Sum of the lines in state value or zero", { lines: out.lines.filter((l) => l.state === "value" || l.state === "zero").map((l) => l.id).join("+") }, asOfDefault),
    derivedLine("S", "Annual saving", S, input.feeTiers ? `${feeX.formula} − ${feeY.formula}` :
      `(${pct(feeX.effective)} − ${pct(feeY.effective)}) × ${plain(VY)}`,
      { f_X: pct(feeX.effective), f_Y: pct(feeY.effective), V_Y: money(VY) }, asOfDefault),
    ...rateLines,
  ];
  return out;
}

function mergeLines(a: ReceiptLine[], b: ReceiptLine[]): ReceiptLine[] {
  return a.map((la, i) => {
    const lb = b[i] as ReceiptLine;
    const va = (la.state === "value" || la.state === "zero") && la.value !== undefined ? new D(la.value) : null;
    const vb = (lb.state === "value" || lb.state === "zero") && lb.value !== undefined ? new D(lb.value) : null;
    if (va === null || vb === null || va.eq(vb)) return la;
    const [lo, hi] = va.lt(vb) ? [va, vb] : [vb, va];
    const { value: _drop, reason: _r, ...rest } = la;
    void _drop;
    void _r;
    return { ...rest, state: "value", range: [money(lo), money(hi)], kind: "estimated" };
  });
}

function totalsOf(s: Scenario, H: Dec | undefined): Totals {
  const t = paybackYears(s.C, s.S);
  const m = paybackMonthsExact(s.C, s.S);
  const cl = H ? classify(s.C, s.S, H) : null;
  return {
    C: money(s.C),
    S: money(s.S),
    VY: money(s.VY),
    tStarYears: t ? t.toDecimalPlaces(2).toFixed(2) : null,
    tStarMonths: m ? Math.round(m.toNumber()) : null,
    N: cl ? money(cl.N) : null,
    class: cl ? cl.class : null,
  };
}

interface Words {
  headline: string;
  reason: string;
  rule: RuleFired;
}

function words(cls: BasicClass, s: Scenario, H: Dec, N: Dec): Words {
  const C = s.C;
  const S = s.S;
  const values: Record<string, string> = { C: money(C), S: money(S), H: H.toString(), N: money(N) };
  const horizonMonths = H.mul(12).toDecimalPlaces(1).toString();
  if (cls === "PAYS_BACK") {
    if (C.gt(0) && S.gt(0)) {
      const exact = paybackMonthsExact(C, S) as Dec;
      const months = exact.lt(1) ? null : Math.round(exact.toNumber());
      const headline = months === null ? "Pays back in under 1 month" : `Pays back in ${months} ${months === 1 ? "month" : "months"}`;
      return {
        headline,
        reason: `The ${usd(C)} switch cost is repaid by an annual saving of ${usd(S)}, leaving you ${usd(N)} ahead after ${H.toString()} ${H.eq(1) ? "year" : "years"}.`,
        rule: { rule: "N_POSITIVE", detail: "N(H) = S × H − C is above zero, with C and S both positive", values },
      };
    }
    if (C.lte(0) && S.gte(0)) {
      return {
        headline: `Pays back at once; ahead by ${usd(N)}`,
        reason: `The switch has no net cost (${usd(C)}) and the annual saving is ${usd(S)}.`,
        rule: { rule: "N_POSITIVE_NO_COST", detail: "C is zero or negative and S is not negative", values },
      };
    }
    const end = C.div(S).toDecimalPlaces(2).toFixed(2);
    return {
      headline: `Ahead by ${usd(N)} at ${H.toString()} years; the lead ends in year ${end}`,
      reason: `The switch starts ${usd(C.abs())} ahead, but holding Y costs ${usd(S.abs())} more per year, so the lead runs out around year ${end}.`,
      rule: { rule: "N_POSITIVE_LEAD_ENDS", detail: "C and S are both negative; the lead ends at C / S", values: { ...values, lead_ends_year: end } },
    };
  }
  if (cls === "NOT_WITHIN_HORIZON") {
    const exact = paybackMonthsExact(C, S) as Dec;
    const months = exact.lt(1) ? "under 1" : String(Math.round(exact.toNumber()));
    return {
      headline: `Pays back in ${months} months, longer than your ${horizonMonths}-month plan`,
      reason: `The annual saving of ${usd(S)} repays the ${usd(C)} cost in ${months} months, but you plan to hold for ${horizonMonths} months, leaving you ${usd(N.abs())} short.`,
      rule: { rule: "N_NOT_POSITIVE_SAVING", detail: "S and C are positive, but N(H) is not above zero", values },
    };
  }
  const diff = S.isNegative() ? `Costs ${usd(S.abs())} more per year to hold` : "No annual saving to repay the cost";
  return {
    headline: S.isNegative() ? `Never pays back: ${diff.toLowerCase()}` : "Never pays back: no annual saving",
    reason: `${diff} (S = ${usd(S)}), so the ${usd(C)} switch cost is not repaid.`,
    rule: { rule: "N_NOT_POSITIVE_NO_SAVING", detail: "N(H) is not above zero and S is zero or negative", values },
  };
}

function deferralView(s: Scenario, H: Dec, g: Dec, mainClass: BasicClass): { view: DeferralView; flips: boolean } | null {
  if (!s.T.gt(0)) return null;
  const growth = cents(s.T.mul(new D(1).plus(g).pow(H).minus(1)));
  const Cdef = s.C.minus(s.T).plus(growth);
  const cl = classify(Cdef, s.S, H);
  return {
    view: { growthLost: money(growth), C: money(Cdef), class: cl.class, assumedGrowth: pct(g) },
    flips: cl.class !== mainClass,
  };
}

/** The verdict engine: a pure function from inputs to a verdict object. */
export function evaluate(input: SwitchInput): Verdict {
  const ctx = input.context ?? {};
  const H = input.holdingYears === undefined ? undefined : dec(input.holdingYears, "holdingYears");
  if (H && !H.gt(0)) throw new Error("holdingYears must be greater than 0");

  const s0 = runScenario(input, 0);
  const ranged = s0.ranged.size > 0;
  const s1 = ranged ? runScenario(input, 1) : null;

  const lines = s1 ? mergeLines(s0.lines, s1.lines) : s0.lines;
  const derived = s1 ? mergeLines(s0.derived, s1.derived) : s0.derived;
  const missing = s0.missing;
  const needs = H ? [] : ["holdingYears"];

  const base: Pick<Verdict, "lines" | "derived" | "missing" | "needs" | "H"> = {
    lines,
    derived,
    missing,
    needs,
    H: H ? H.toString() : null,
  };

  // Rule 1: INCOMPLETE.
  if (missing.length > 0) {
    return {
      ...base,
      class: "INCOMPLETE",
      headline: `Incomplete: ${missing.join(", ")} missing`,
      reason: `No verdict until these lines are filled in: ${missing.join(", ")}. No payback is shown.`,
      rulesFired: [{ rule: "INCOMPLETE", detail: "A required line is unknown and has no range", values: { missing: missing.join(",") } }],
      flags: [],
      C: null,
      S: null,
      VY: null,
      tStarYears: null,
      tStarMonths: null,
      N: null,
    };
  }

  // Rule 2: both ends of any range.
  const scenarios = s1 ? [s0, s1].sort((a, b) => a.C.comparedTo(b.C)) : [s0];
  const low = scenarios[0] as Scenario;
  const high = scenarios[scenarios.length - 1] as Scenario;
  const lowT = totalsOf(low, H);
  const highT = totalsOf(high, H);

  // Flags.
  const flags: Flag[] = [];
  const add = (f: Flag): void => {
    if (!flags.includes(f)) flags.push(f);
  };
  for (const sc of scenarios) {
    if (sc.T.gt(0) && sc.T.gt(sc.C.mul(CONFIG.TAX_DOMINANT_FRACTION))) add("TAX_DOMINANT");
  }
  if (ctx.avgDailyVolume !== undefined) {
    const adv = dec(ctx.avgDailyVolume, "avgDailyVolume");
    if (s0.A.gt(adv.mul(CONFIG.SIZE_FRACTION_OF_ADV))) add("SIZE");
  }
  if (ranged || s0.anyStale || s0.anyEstimated) add("ESTIMATE");
  if (s0.anyStale) add("STALE_CURATED");
  if (H) {
    const changes = ctx.feeChanges ?? [];
    if (changes.some((c) => dec(c.atYears, "feeChanges.atYears").gt(0) && dec(c.atYears, "feeChanges.atYears").lt(H))) add("WAIVER_ENDS");
  }
  const loss = input.tax.account === "taxable" && s0.G !== null && s0.G.isNegative();
  if (loss) {
    const u = input.tax.lossUsable;
    if (u !== "no") add("LOSS_USABILITY_ASSUMED");
    if (ctx.xIsSecurity && ctx.ySubstantiallyIdentical) add("WASH_SALE_RISK");
  }
  const elig = ctx.eligibility;
  if (elig && (elig.qualifiedOnly || (elig.minimum !== undefined && s0.A.lt(dec(elig.minimum, "eligibility.minimum"))))) add("ELIGIBILITY");
  if (ctx.stakingExcluded || (ctx.unpriced && ctx.unpriced.length > 0)) add("UNPRICED");

  // No horizon: payback only.
  if (!H) {
    const t = ranged ? null : lowT;
    return {
      ...base,
      class: null,
      headline: t && t.tStarMonths !== null ? `Pays back in ${t.tStarMonths} months. Enter how long you plan to hold Y for a verdict.` : "Enter how long you plan to hold Y for a verdict.",
      reason: "The planned holding time is needed to classify the result.",
      rulesFired: [{ rule: "NEEDS_HORIZON", detail: "H is not yet entered, so only payback time is returned", values: {} }],
      flags,
      C: ranged ? null : lowT.C,
      S: ranged ? null : lowT.S,
      VY: ranged ? null : lowT.VY,
      tStarYears: ranged ? null : lowT.tStarYears,
      tStarMonths: ranged ? null : lowT.tStarMonths,
      N: null,
      ...(ranged ? { range: { low: lowT, high: highT, causes: [...s0.ranged] } } : {}),
    };
  }

  // Rule 7: DEPENDS if the ends classify differently.
  if (ranged && lowT.class !== highT.class) {
    const causes = [...s0.ranged];
    return {
      ...base,
      class: "DEPENDS",
      headline: `Depends on ${causes.join(" and ")}`,
      reason: `With the lower-cost end the result is ${lowT.class}, with the higher-cost end ${highT.class}. Enter ${causes.join(" and ")} to narrow it.`,
      rulesFired: [
        {
          rule: "RANGE_SPREAD",
          detail: "The low and high ends of a range classify differently",
          values: { low_class: String(lowT.class), high_class: String(highT.class), low_N: String(lowT.N), high_N: String(highT.N), causes: causes.join(",") },
        },
      ],
      flags,
      C: null,
      S: null,
      VY: null,
      tStarYears: null,
      tStarMonths: null,
      N: null,
      range: { low: lowT, high: highT, causes },
    };
  }

  // One class (single scenario, or both ends agree). Words come from the higher-cost end, the cautious reading.
  const cls = (ranged ? highT.class : lowT.class) as BasicClass;
  const w = words(cls, high, H, new D(ranged ? (highT.N as string) : (lowT.N as string)));

  let deferral: DeferralView | undefined;
  if (!ranged && ctx.deferralGrowth !== undefined && input.tax.account === "taxable") {
    const g = dec(ctx.deferralGrowth, "deferralGrowth");
    const dv = deferralView(s0, H, g, cls);
    if (dv) {
      deferral = dv.view;
      if (dv.flips) add("DEFERRAL_FLIPS");
    }
  }

  const single = !ranged;
  return {
    ...base,
    class: cls as VerdictClass,
    headline: w.headline,
    reason: w.reason,
    rulesFired: [w.rule],
    flags,
    C: single ? lowT.C : null,
    S: single ? lowT.S : null,
    VY: single ? lowT.VY : null,
    tStarYears: single ? lowT.tStarYears : null,
    tStarMonths: single ? lowT.tStarMonths : null,
    N: single ? lowT.N : null,
    ...(ranged ? { range: { low: lowT, high: highT, causes: [...s0.ranged] } } : {}),
    ...(deferral ? { deferral } : {}),
  };
}
