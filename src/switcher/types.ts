// Types for the verdict engine (Spec v2, sections 4 to 7).

export type LineState = "value" | "zero" | "na" | "unknown";
export type LineKind = "fetched" | "curated" | "user" | "estimated" | "derived";

export interface ReceiptLine {
  id: string; // "X1", "Y2", "T" ...
  label: string;
  state: LineState;
  value?: string; // decimal string, USD, 2 dp after rounding
  range?: [string, string];
  formula: string; // human-readable, with inputs filled in
  inputs: Record<string, string>;
  kind: LineKind;
  source?: { name: string; url?: string };
  asOf: string; // ISO timestamp (fetched) or last_reviewed date (curated)
  stale?: boolean;
  reason?: string; // required when state is "zero" or "na"
}

export type VerdictClass = "PAYS_BACK" | "NOT_WITHIN_HORIZON" | "NEVER" | "DEPENDS" | "INCOMPLETE";

export type Flag =
  | "TAX_DOMINANT"
  | "SIZE"
  | "ESTIMATE"
  | "STALE_CURATED"
  | "WAIVER_ENDS"
  | "WASH_SALE_RISK"
  | "LOSS_USABILITY_ASSUMED"
  | "DEFERRAL_FLIPS"
  | "ELIGIBILITY"
  | "UNPRICED";

export type SellId = "X1" | "X2" | "X3" | "X4" | "X5" | "X6";
export type BuyId = "Y1" | "Y2" | "Y3" | "Y4" | "Y5";

export interface LineMeta {
  kind?: LineKind;
  source?: { name: string; url?: string };
  /** ISO date or timestamp. Curated lines older than the stale threshold set stale and fire STALE_CURATED. */
  asOf?: string;
  /** Set by the caller for a live quote older than its TTL. */
  stale?: boolean;
}

/**
 * How one cost line is supplied. Rates are decimal fractions as strings ("0.0025" = 0.25%).
 * Rate lines are charged on the amount A (sale side) or on the cash for Y (buy side).
 * A line left out of the input is state "na" ("Not applicable to this switch").
 */
export type LineSpec =
  | ({ state?: "value"; rate?: string; usd?: string } & LineMeta)
  | ({ state: "na"; reason: string } & LineMeta)
  | ({ state: "unknown"; rateRange?: [string, string]; usdRange?: [string, string] } & LineMeta);

export interface TaxInput {
  /**
   * taxable: needs basis and rate. advantaged: T = 0. non_us: no estimate. conversion: tax-free share-class
   * conversion at the fund company, T = 0 (confirm with the provider). skipped: Stage 1, a fees-only receipt.
   */
  account: "taxable" | "advantaged" | "non_us" | "conversion" | "skipped";
  /** Cost basis in USD, or "unknown" for a range from zero gain to zero basis. Required when taxable. */
  basis?: string;
  /** Combined rate as a decimal fraction (the caller picks short or long term, adds NIIT and state). */
  rate?: string;
  /** Asked only when there is a loss. Missing is treated as "unsure". */
  lossUsable?: "yes" | "no" | "unsure";
}

export interface ContextInput {
  /** ISO date/timestamp used to judge curated staleness. */
  now?: string;
  avgDailyVolume?: string;
  /** Assumed annual growth for the deferral line. Without it the deferral line is not shown. */
  deferralGrowth?: string;
  xIsSecurity?: boolean;
  ySubstantiallyIdentical?: boolean;
  /** Net-fee changes (for example a waiver ending), in years from now. */
  feeChanges?: { side: "X" | "Y"; atYears: string; label?: string }[];
  stakingExcluded?: boolean;
  unpriced?: string[];
  eligibility?: { minimum?: string; qualifiedOnly?: boolean };
}

export interface SwitchInput {
  amount: string;
  /** Planned holding time for Y, years. Without it the engine returns payback only. */
  holdingYears?: string;
  /** Annual net holding-cost rates as decimal fractions. A real zero is "0". */
  fX: string;
  fY: string;
  feeTiers?: Partial<Record<'X' | 'Y', { thresholdUsd: string; rateAbove: string }>>;
  sell?: Partial<Record<SellId, LineSpec>>;
  buy?: Partial<Record<BuyId, LineSpec>>;
  tax: TaxInput;
  /** Where the two annual rates came from, so the receipt can show source and date and flag stale curated rates. */
  feeMeta?: { fX?: LineMeta & { label?: string }; fY?: LineMeta & { label?: string } };
  context?: ContextInput;
}

export interface Totals {
  C: string;
  S: string;
  VY: string;
  tStarYears: string | null;
  tStarMonths: number | null;
  N: string | null;
  class: Exclude<VerdictClass, "DEPENDS" | "INCOMPLETE"> | null;
}

export interface RuleFired {
  rule: string;
  detail: string;
  values: Record<string, string>;
}

export interface DeferralView {
  /** T x ((1 + g)^H - 1): growth lost on the tax money. Informational. */
  growthLost: string;
  /** C - T + growthLost. */
  C: string;
  class: Exclude<VerdictClass, "DEPENDS" | "INCOMPLETE">;
  assumedGrowth: string;
}

export interface Verdict {
  class: VerdictClass | null;
  headline: string;
  reason: string;
  rulesFired: RuleFired[];
  flags: Flag[];
  /** Null when a range is present (see range) or the verdict is INCOMPLETE. */
  C: string | null;
  S: string | null;
  VY: string | null;
  tStarYears: string | null;
  tStarMonths: number | null;
  N: string | null;
  H: string | null;
  /** Present when an input is a range. Low = lower-cost end, high = higher-cost end. */
  range?: { low: Totals; high: Totals; causes: string[] };
  /** Cost lines: X1..X6, Y1..Y5 and T. C is the sum of those in state value or zero. */
  lines: ReceiptLine[];
  /** P, cash for Y, V_Y, C, S: shown on the receipt, never summed into C. */
  derived: ReceiptLine[];
  missing: string[];
  needs: string[];
  deferral?: DeferralView;
}
