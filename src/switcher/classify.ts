import { D, cents, type Dec } from "./money.js";

export type BasicClass = "PAYS_BACK" | "NOT_WITHIN_HORIZON" | "NEVER";

/**
 * Spec v2 section 6, classification by the sign of N(H) = S x H - C.
 *   N > 0                      -> PAYS_BACK
 *   N <= 0 and S > 0 and C > 0 -> NOT_WITHIN_HORIZON
 *   otherwise (N <= 0)         -> NEVER
 * N exactly zero is not ahead. C and S are the already-rounded line values.
 */
export function classify(C: Dec, S: Dec, H: Dec): { class: BasicClass; N: Dec } {
  const N = cents(S.mul(H).minus(C));
  if (N.gt(0)) return { class: "PAYS_BACK", N };
  if (S.gt(0) && C.gt(0)) return { class: "NOT_WITHIN_HORIZON", N };
  return { class: "NEVER", N };
}

/** Payback time in years, C / S, only when both are positive. */
export function paybackYears(C: Dec, S: Dec): Dec | null {
  if (C.gt(0) && S.gt(0)) return C.div(S);
  return null;
}

/** Payback months = C / S x 12, unrounded. */
export function paybackMonthsExact(C: Dec, S: Dec): Dec | null {
  const t = paybackYears(C, S);
  return t ? t.mul(12) : null;
}

export const ZERO = new D(0);
