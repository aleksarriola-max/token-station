// Glue: turns the form, the curated records and the live quotes into engine inputs. The engine does all
// the arithmetic; this module only chooses which lines apply and where each number came from.
// Rule (Spec v2): a missing source is an unknown line, never a guess.
import { midPrice, walkBook, evaluate, type Level, type LineSpec, type SellId, type BuyId, type SwitchInput, type Verdict } from "./index";
import { D } from "./money";

export type VenueKey = "coinbase" | "kraken" | "binanceus";

export interface CuratedRow {
  record_type: "instrument" | "venue_fee" | "tax_rule";
  key: string;
  data: Record<string, any>;
  source_url: string;
  last_reviewed: string;
  confidence: string;
}

export interface Quote {
  venue: VenueKey;
  pair: string;
  best_bid: number;
  best_ask: number;
  bids: Level[];
  asks: Level[];
  source_url: string;
  fetched_at: string;
  stale: boolean;
}

export interface FormState {
  x: string;
  y: string;
  xVenue: VenueKey;
  yVenue: VenueKey;
  amount: string;
  holdingYears: string;
  /** Brokerage commission per trade, USD. Assumed 0; the user can change it. */
  commissionUsd: string;
  /** Full bid-ask spread in percent, for an ETF whose spread is not in the curated data. */
  spreadX: string;
  spreadY: string;
  useConversion: boolean;
  /** Move cash out of the exchange by wire instead of ACH (crypto sell side only). */
  wire?: boolean;
  tax: {
    enabled: boolean; // Stage 2 on
    account: "taxable" | "advantaged" | "non_us";
    basis: string; // dollars, "unknown", or ""
    term: "short" | "long";
    longTermRate: "0" | "15" | "20";
    shortTermRate: string; // percent, the user's marginal ordinary rate
    niit: boolean;
    stateRate: string; // percent, optional
    lossUsable: "yes" | "no" | "unsure";
    deferralGrowth: string; // percent a year, blank = no deferral line
  };
}

export interface Ctx {
  curated: CuratedRow[];
  quotes: Quote[];
  now: string; // ISO
}

export const VENUE_FEE_KEY: Record<VenueKey, string> = {
  coinbase: "coinbase_advanced_intro",
  kraken: "kraken_pro_tier1",
  binanceus: "binanceus_base",
};
export const VENUE_LABEL: Record<VenueKey, string> = { coinbase: "Coinbase Advanced", kraken: "Kraken Pro", binanceus: "Binance.US" };

const find = (c: Ctx, type: CuratedRow["record_type"], key: string): CuratedRow | undefined =>
  c.curated.find((r) => r.record_type === type && r.key === key);

const na = (reason: string): LineSpec => ({ state: "na", reason });
const unknown = (): LineSpec => ({ state: "unknown" });
const pctToFraction = (p: string): string => new D(p).div(100).toString();
const isNum = (s: string): boolean => s.trim() !== "" && /^-?\d+(\.\d+)?$/.test(s.trim());

export function neededQuotes(f: FormState, c: Ctx): { venue: VenueKey; pair: string }[] {
  const out: { venue: VenueKey; pair: string }[] = [];
  for (const [key, venue] of [[f.x, f.xVenue], [f.y, f.yVenue]] as const) {
    const i = find(c, "instrument", key);
    if (i?.data.instrument_type === "crypto") out.push({ venue, pair: `${key}-USD` });
  }
  return out;
}

export function conversionAvailable(f: FormState, c: Ctx): boolean {
  const x = find(c, "instrument", f.x);
  const y = find(c, "instrument", f.y);
  return Boolean(
    x && y && x.data.tax_free_conversion_available === true && x.data.issuer === y.data.issuer && x.data.exposure_group === y.data.exposure_group && y.data.instrument_type === "etf",
  );
}

interface Side {
  lines: Partial<Record<SellId | BuyId, LineSpec>>;
  fee: { rate: string; meta: { kind: "curated"; asOf: string; source: { name: string; url: string }; label: string } } | null;
}

function holdingCost(i: CuratedRow, label: string) {
  const rate = i.data.ratio_net as string | undefined;
  return rate === undefined
    ? null
    : { rate, meta: { kind: "curated" as const, asOf: i.last_reviewed, source: { name: `${i.key} expense ratio`, url: i.source_url }, label } };
}

function quoteFor(c: Ctx, venue: VenueKey, key: string): Quote | undefined {
  return c.quotes.find((q) => q.venue === venue && q.pair === `${key}-USD`);
}

function cryptoSide(kind: "sell" | "buy", i: CuratedRow, venue: VenueKey, usd: string, c: Ctx): Side["lines"] {
  const feeRow = find(c, "venue_fee", VENUE_FEE_KEY[venue]);
  const q = quoteFor(c, venue, i.key);
  const commission: SellId & BuyId = (kind === "sell" ? "X1" : "Y1") as never;
  const spreadId = kind === "sell" ? "X3" : "Y2";
  const slipId = kind === "sell" ? "X4" : "Y3";
  const out: Side["lines"] = {};
  out[commission as SellId] = feeRow
    ? {
        rate: feeRow.data.taker,
        kind: "curated",
        asOf: feeRow.last_reviewed,
        source: { name: `${VENUE_LABEL[venue]} taker fee (${feeRow.data.tier})${feeRow.confidence === "unconfirmed" ? ", unconfirmed" : ""}`, url: feeRow.source_url },
      }
    : unknown();
  if (!q || q.bids.length === 0 || q.asks.length === 0) {
    out[spreadId as SellId] = unknown();
    out[slipId as SellId] = unknown();
    return out;
  }
  const mid = midPrice(String(q.best_bid), String(q.best_ask));
  const walk = walkBook(kind === "sell" ? q.bids : q.asks, usd, kind, mid);
  const meta = {
    kind: "fetched" as const,
    asOf: q.fetched_at,
    stale: q.stale || (new Date(c.now).getTime() - new Date(q.fetched_at).getTime()) / 1000 > 60,
    source: { name: `${VENUE_LABEL[venue]} order book, ${i.key}-USD`, url: q.source_url },
  };
  const halfSpread = new D(walk.costBeyondMidUsd).minus(walk.slippageUsd);
  out[spreadId as SellId] = { usd: halfSpread.toFixed(2), ...meta };
  out[slipId as SellId] = walk.insufficientDepth ? { state: "unknown" as const, ...meta } : { usd: walk.slippageUsd, ...meta };
  return out;
}

function etfSide(kind: "sell" | "buy", i: CuratedRow, f: FormState, override: string): Side["lines"] {
  const out: Side["lines"] = {};
  const commission = kind === "sell" ? "X1" : "Y1";
  const spread = kind === "sell" ? "X3" : "Y2";
  const slip = kind === "sell" ? "X4" : "Y3";
  out[commission as SellId] = { usd: f.commissionUsd.trim() === "" ? "0" : f.commissionUsd, kind: "user" };
  const median = i.data.median_spread_30d as string | undefined;
  if (median !== undefined) {
    out[spread as SellId] = {
      rate: new D(median).div(2).toString(),
      kind: "curated",
      asOf: i.last_reviewed,
      source: { name: `${i.key} 30-day median spread (half taken)`, url: i.source_url },
    };
  } else if (isNum(override)) {
    out[spread as SellId] = { rate: new D(pctToFraction(override)).div(2).toString(), kind: "user" };
  } else {
    out[spread as SellId] = unknown();
  }
  out[slip as SellId] = na("Not modeled for exchange-traded funds in this version; the size flag warns on large orders");
  return out;
}

function fundSide(kind: "sell" | "buy", i: CuratedRow): Side["lines"] {
  const out: Side["lines"] = {};
  const feeField = kind === "sell" ? "exit_fee" : "purchase_fee";
  const feeId = kind === "sell" ? "X2" : "Y5";
  const fee = i.data[feeField] as string | undefined;
  out[feeId as SellId] =
    fee === undefined ? unknown() : { rate: fee, kind: "curated", asOf: i.last_reviewed, source: { name: `${i.key} ${kind === "sell" ? "redemption" : "purchase"} fee`, url: i.source_url } };
  if (kind === "sell") {
    out["X1"] = na("Mutual funds trade at NAV with no commission");
    out["X3"] = na("Mutual funds price at NAV: no spread");
    out["X4"] = na("Mutual funds price at NAV: no slippage");
  } else {
    out["Y1"] = na("Mutual funds trade at NAV with no commission");
    out["Y2"] = na("Mutual funds price at NAV: no spread");
    out["Y3"] = na("Mutual funds price at NAV: no slippage");
  }
  return out;
}

function tokenizedSide(kind: "sell" | "buy", i: CuratedRow): Side["lines"] {
  const out = fundSide(kind, i);
  const why = "No exchange market: redeemed or subscribed with the issuer";
  if (kind === "sell") { out["X1"] = na(why); out["X3"] = na(why); out["X4"] = na(why); }
  else { out["Y1"] = na(why); out["Y2"] = na(why); out["Y3"] = na(why); }
  return out;
}

export interface Built {
  input: SwitchInput;
  taxRate: { base: string; niit: string; state: string; total: string } | null;
  conversion: boolean;
  errors: string[];
}

/** cashForY is the second-pass amount for the buy-side book walk; the first pass uses the amount itself. */
export function buildInput(f: FormState, c: Ctx, cashForY?: string): Built {
  const errors: string[] = [];
  const x = find(c, "instrument", f.x);
  const y = find(c, "instrument", f.y);
  if (!x || !y) throw new Error("Pick two instruments from the curated list");
  if (f.x === f.y) errors.push("Pick two different instruments.");
  if (!isNum(f.amount) || Number(f.amount) <= 0) errors.push("Enter an amount above zero.");

  if (f.tax.enabled && f.tax.account === "taxable") {
    if (f.tax.basis !== "" && f.tax.basis !== "unknown" && (!isNum(f.tax.basis) || new D(f.tax.basis).isNegative())) {
      errors.push("Enter a non-negative cost basis or choose unknown.");
    }
    if (f.tax.stateRate !== "" && (!isNum(f.tax.stateRate) || new D(f.tax.stateRate).lt(0) || new D(f.tax.stateRate).gt(100))) {
      errors.push("Enter a state tax percentage between 0 and 100.");
    }
  }

  const conversion = f.useConversion && conversionAvailable(f, c);
  const A = isNum(f.amount) && Number(f.amount) > 0 ? f.amount : "0.01";
  const cash = cashForY ?? A;

  const side = (kind: "sell" | "buy", i: CuratedRow, venue: VenueKey, usd: string): Side["lines"] => {
    const t = i.data.instrument_type;
    if (t === "crypto") return cryptoSide(kind, i, venue, usd, c);
    if (t === "mutual_fund") return fundSide(kind, i);
    if (t === "tokenized_fund") return tokenizedSide(kind, i);
    return etfSide(kind, i, f, kind === "sell" ? f.spreadX : f.spreadY);
  };

  let sell = side("sell", x, f.xVenue, A) as Partial<Record<SellId, LineSpec>>;
  let buy = side("buy", y, f.yVenue, cash) as Partial<Record<BuyId, LineSpec>>;
  if (conversion) {
    const why = "Share-class conversion: nothing is sold or bought";
    sell = { X1: na(why), X2: na(why), X3: na(why), X4: na(why) };
    buy = { Y1: na(why), Y2: na(why), Y3: na(why), Y5: na(why) };
  }
  // Transfers and withdrawals were not verified for any venue: listed as not priced, never guessed.
  const notPriced = "Not priced in this version: withdrawal, wire and brokerage transfer fees are not verified";
  sell.X5 = na(notPriced);
  sell.X6 = na(notPriced);
  if (x.data.instrument_type === "crypto" && !conversion) {
    const vf = find(c, "venue_fee", VENUE_FEE_KEY[f.xVenue]);
    const fee = vf?.data[f.wire ? "wire_withdrawal" : "ach_withdrawal"] as string | undefined;
    if (vf && fee !== undefined) {
      sell.X6 = {
        usd: fee,
        kind: "curated",
        asOf: vf.last_reviewed,
        source: { name: `${VENUE_LABEL[f.xVenue]} ${f.wire ? "wire" : "ACH"} withdrawal to your bank${vf.confidence === "unconfirmed" || vf.confidence === "secondary" ? ", " + vf.confidence : ""}`, url: String(vf.data.bank_withdrawal_source_url ?? vf.source_url) },
      };
    }
  }
  buy.Y4 = na(notPriced);

  const fx = holdingCost(x, `Annual holding cost of ${x.key}`);
  const fy = holdingCost(y, `Annual holding cost of ${y.key}`);
  if (!fx || !fy) errors.push("Select or enter the annual fee for each fund to calculate the receipt.");

  // Tax.
  let tax: SwitchInput["tax"];
  let taxRate: Built["taxRate"] = null;
  if (conversion) {
    tax = { account: "conversion" };
  } else if (!f.tax.enabled) {
    tax = { account: "skipped" };
  } else if (f.tax.account === "advantaged") {
    tax = { account: "advantaged" };
  } else if (f.tax.account === "non_us") {
    tax = { account: "non_us" };
  } else {
    const rule = find(c, "tax_rule", "us_2026_federal");
    const base = f.tax.term === "long" ? pctToFraction(f.tax.longTermRate) : isNum(f.tax.shortTermRate) ? pctToFraction(f.tax.shortTermRate) : undefined;
    const niit = f.tax.niit && rule ? String(rule.data.niit_rate) : "0";
    const state = isNum(f.tax.stateRate) ? pctToFraction(f.tax.stateRate) : "0";
    if (base === undefined) {
      tax = { account: "taxable", ...(isNum(f.tax.basis) || f.tax.basis === "unknown" ? { basis: f.tax.basis } : {}), lossUsable: f.tax.lossUsable };
    } else {
      const total = new D(base).plus(niit).plus(state);
      taxRate = { base, niit, state, total: total.toString() };
      tax = {
        account: "taxable",
        rate: total.toString(),
        ...(isNum(f.tax.basis) || f.tax.basis === "unknown" ? { basis: f.tax.basis } : {}),
        lossUsable: f.tax.lossUsable,
      };
    }
  }

  const input: SwitchInput = {
    amount: A,
    ...(isNum(f.holdingYears) && Number(f.holdingYears) > 0 ? { holdingYears: f.holdingYears } : {}),
    fX: fx?.rate ?? "0",
    fY: fy?.rate ?? "0",
    sell,
    buy,
    tax,
    feeMeta: { ...(fx ? { fX: fx.meta } : {}), ...(fy ? { fY: fy.meta } : {}) },
    context: {
      now: c.now,
      xIsSecurity: x.data.instrument_type !== "crypto",
      ySubstantiallyIdentical: x.data.exposure_group === y.data.exposure_group && y.data.instrument_type !== "crypto",
      stakingExcluded: (x.data.instrument_type === "crypto" && f.x === "ETH") || (y.data.instrument_type === "crypto" && f.y === "ETH"),
      unpriced: [
        "Transfer into the new holding, brokerage transfer fees, and any fee your own bank charges (not verified)",
        "Time out of the market and settlement delay",
        "Custody risk",
        "ETF premium or discount to NAV and tracking difference",
        "Future fee changes",
      ],
      ...(f.tax.enabled && isNum(f.tax.deferralGrowth) ? { deferralGrowth: pctToFraction(f.tax.deferralGrowth) } : {}),
      eligibility: {
        ...(y.data.eligibility === "qualified_purchasers" || x.data.eligibility === "qualified_purchasers" ? { qualifiedOnly: true } : {}),
        ...(y.data.minimum_investment && isNum(String(y.data.minimum_investment)) ? { minimum: String(y.data.minimum_investment) } : {}),
      },
    },
  };
  return { input, taxRate, conversion, errors };
}

export interface Priced {
  built: Built;
  verdict: Verdict | null;
  errors: string[];
}

/** Two passes: cash for Y depends only on the sale side and tax, so the buy-side book walk is exact on pass two. */
export function price(f: FormState, c: Ctx): Priced {
  const first = buildInput(f, c);
  if (first.errors.length) return { built: first, verdict: null, errors: first.errors };
  const v1 = evaluate(first.input);
  const cash = v1.derived.find((l) => l.id === "CASH_Y")?.value;
  const second = cash ? buildInput(f, c, cash) : first;
  return { built: second, verdict: evaluate(second.input), errors: [] };
}
