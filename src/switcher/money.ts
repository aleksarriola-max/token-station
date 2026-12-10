import Decimal from "decimal.js";

/** Decimal type for all money math. Floats are not allowed in the engine. */
export const D = Decimal.clone({ precision: 60, rounding: Decimal.ROUND_HALF_UP });
export type Dec = InstanceType<typeof D>;

/** Round to cents, half up (ties away from zero). Applied when a line is produced. */
export const cents = (x: Decimal.Value): Dec => new D(x).toDecimalPlaces(2, Decimal.ROUND_HALF_UP);

/** Decimal string with 2 dp. Negative zero is normalised to "0.00". */
export const money = (x: Decimal.Value): string => {
  const c = cents(x);
  return c.isZero() ? "0.00" : c.toFixed(2);
};

const group = (s: string): string => s.replace(/\B(?=(\d{3})+(?!\d))/g, ",");

/** "$1,234.56" or "-$1,234.56" for headline text. */
export const usd = (x: Decimal.Value): string => {
  const c = cents(x);
  const abs = c.abs().toFixed(2);
  const [whole, frac] = abs.split(".") as [string, string];
  return `${c.isNegative() && !c.isZero() ? "-" : ""}$${group(whole)}.${frac}`;
};

/** Amount with grouping, no symbol: "10,000.00". */
export const plain = (x: Decimal.Value): string => {
  const c = cents(x);
  const [whole, frac] = c.abs().toFixed(2).split(".") as [string, string];
  return `${c.isNegative() && !c.isZero() ? "-" : ""}${group(whole)}.${frac}`;
};

/** A fraction as a percent string: 0.0025 -> "0.25%". */
export const pct = (rate: Decimal.Value): string => `${new D(rate).mul(100).toDecimalPlaces(6).toString()}%`;

export const dec = (x: Decimal.Value, what: string): Dec => {
  let v: Dec;
  try {
    v = new D(x);
  } catch {
    throw new Error(`${what} is not a number: ${String(x)}`);
  }
  if (!v.isFinite()) throw new Error(`${what} is not finite: ${String(x)}`);
  return v;
};
