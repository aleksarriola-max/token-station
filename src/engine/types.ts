// Verdict engine v2 types. The engine is a pure function: no network, no clock, no model.

export const RULE_VERSION = '2.0.0'

/** Holder-count flag threshold, decided Dec 8, 2026: flag at 100 holders or fewer. */
export const LOW_HOLDERS_MAX = 100

export type Persona =
  | 'us_retail'
  | 'us_accredited'
  | 'us_qualified_purchaser'
  | 'non_us_individual'
  | 'non_us_institution'

export const RETAIL_PERSONAS: readonly Persona[] = ['us_retail', 'non_us_individual']
export const INSTITUTION_PERSONAS: readonly Persona[] = [
  'us_qualified_purchaser',
  'non_us_institution',
]

/** How a yield figure was measured. Only same-convention, net-of-fee yields may be ranked. */
export type YieldConvention = 'apy_7d' | 'sec_30d' | 'money_market_7d' | 'tbill_bey'

export interface YieldFact {
  value: number // percent, e.g. 3.89
  convention: YieldConvention
  /** true = already net of fund expenses; false = gross; null = not established. */
  isNet: boolean | null
  asOf: string // ISO date
}

export interface ProductInput {
  id: string
  eligibility: Persona[]
  minInUsd: number | null
  minOutUsd: number | null
  /** Headline fee, percent per year. Null when not established. */
  feePct: number | null
  yield: YieldFact | null
  twinYield: YieldFact | null
  holders: number | null
  /** B1: redemption works 24/7 with a confirmed route. null = unverified. */
  redeem24x7: boolean | null
  /** B2: accepted as collateral somewhere, confirmed. null = unverified. */
  collateralAccepted: boolean | null
  /** B3: registered fund with on-chain access at a low minimum. */
  registeredFundOnChain: boolean
  redemptionBusinessDaysOnly: boolean
  dataStale: boolean
  sourcesDisagree: boolean
}

export interface UserInput {
  persona: Persona
  /** Optional. When absent, the minimum barrier (Rule 2) cannot fire. */
  budgetUsd?: number
  /** "I need on-chain dollars as 24/7 collateral." */
  needsCollateral?: boolean
}

export type Outcome = 'YES' | 'NO' | 'NO_CLEAR_EDGE' | 'CANNOT_BUY'

export type FlagCode =
  | 'LOW_HOLDERS'
  | 'BUSINESS_DAYS_ONLY'
  | 'STALE_DATA'
  | 'SOURCES_DISAGREE'
  | 'YIELD_NOT_COMPARABLE'

export type RuleId =
  | 'R1_ELIGIBILITY'
  | 'R2_MINIMUM'
  | 'R3_COST_NO_BENEFIT'
  | 'R4_YES_INSTITUTION'
  | 'R5_YES_RETAIL'
  | 'R6_DEFAULT'

export interface Reason {
  rule: RuleId
  text: string
  /** The numbers behind the rule, shown next to the verdict. */
  inputs: Record<string, string | number | boolean | null>
}

export interface Flag {
  code: FlagCode
  text: string
}

export interface Verdict {
  ruleVersion: string
  productId: string
  persona: Persona
  outcome: Outcome
  headline: string
  reasons: Reason[]
  flags: Flag[]
}
