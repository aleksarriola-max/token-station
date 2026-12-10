// Flag thresholds. One place, per Spec v2 section 6 ("Each has a numeric threshold in one config file").
export const CONFIG = {
  /** TAX_DOMINANT: T > 0 and T is more than this fraction of C. */
  TAX_DOMINANT_FRACTION: "0.5",
  /** SIZE: A exceeds this fraction of average daily volume (working default; Phase 0 sets it per pair). */
  SIZE_FRACTION_OF_ADV: "0.01",
  /** STALE_CURATED: a curated field last reviewed more than this many days ago. */
  STALE_CURATED_DAYS: 35,
} as const;
