import { D, type Dec } from "./money.js";

export type Level = [price: string, size: string];

export interface BookWalk {
  /** Quote-currency amount actually spent (or received), at most the requested amount. */
  filledUsd: string;
  /** Base-currency quantity bought or sold. */
  quantity: string;
  /** Volume-weighted average price. */
  avgPrice: string;
  /** Best price at the touch (best ask for a buy, best bid for a sell). */
  touchPrice: string;
  /** Cost beyond the touch price, in USD. Zero when the order fills at the first level. */
  slippageUsd: string;
  /** Cost beyond the mid price in USD (half-spread plus slippage). */
  costBeyondMidUsd: string;
  /** True when the book shown is too shallow to fill the amount. */
  insufficientDepth: boolean;
}

/**
 * Walk a book at a USD size. For a buy, pass asks (best first); for a sell, pass bids (best first).
 * The browser runs this; the user's amount never reaches a server (Spec v2, section 10).
 */
export function walkBook(levels: Level[], usd: string, side: "buy" | "sell", mid: string): BookWalk {
  if (levels.length === 0) throw new Error("empty book");
  const target = new D(usd);
  let remaining: Dec = target;
  let qty: Dec = new D(0);
  let spent: Dec = new D(0);
  for (const [p, s] of levels) {
    if (remaining.lte(0)) break;
    const price = new D(p);
    const size = new D(s);
    const levelUsd = price.mul(size);
    const takeUsd = Dec_min(remaining, levelUsd);
    qty = qty.plus(takeUsd.div(price));
    spent = spent.plus(takeUsd);
    remaining = remaining.minus(takeUsd);
  }
  const touch = new D((levels[0] as Level)[0]);
  const avg = qty.isZero() ? touch : spent.div(qty);
  // Buy pays above the touch, sell receives below it.
  const slipPerUnit = side === "buy" ? avg.minus(touch) : touch.minus(avg);
  const midD = new D(mid);
  const beyondMidPerUnit = side === "buy" ? avg.minus(midD) : midD.minus(avg);
  return {
    filledUsd: spent.toDecimalPlaces(2).toFixed(2),
    quantity: qty.toFixed(8),
    avgPrice: avg.toDecimalPlaces(2).toFixed(2),
    touchPrice: touch.toFixed(2),
    slippageUsd: slipPerUnit.mul(qty).toDecimalPlaces(2).toFixed(2),
    costBeyondMidUsd: beyondMidPerUnit.mul(qty).toDecimalPlaces(2).toFixed(2),
    insufficientDepth: remaining.gt(0),
  };
}

function Dec_min(a: Dec, b: Dec): Dec {
  return a.lt(b) ? a : b;
}

/** Mid price of the touch. */
export function midPrice(bestBid: string, bestAsk: string): string {
  return new D(bestBid).plus(new D(bestAsk)).div(2).toString();
}
