import {
  INSTITUTION_PERSONAS,
  LOW_HOLDERS_MAX,
  RETAIL_PERSONAS,
  RULE_VERSION,
  type Flag,
  type Outcome,
  type Persona,
  type ProductInput,
  type Reason,
  type UserInput,
  type Verdict,
} from './types'

export const PERSONA_LABEL: Record<Persona, string> = {
  us_retail: 'a US retail investor',
  us_accredited: 'a US accredited investor',
  us_qualified_purchaser: 'a US qualified purchaser',
  non_us_individual: 'a non-US individual',
  non_us_institution: 'a non-US institution',
}

const isRetail = (p: Persona) => RETAIL_PERSONAS.includes(p)
const isInstitution = (p: Persona) => INSTITUTION_PERSONAS.includes(p)

/** Net yield is comparable only when both sides share a convention and both are net of fees. */
function comparableYields(product: ProductInput) {
  const a = product.yield
  const b = product.twinYield
  if (!a || !b) return null
  if (a.convention !== b.convention) return null
  if (a.isNet !== true || b.isNet !== true) return null
  return { product: a.value, twin: b.value, convention: a.convention }
}

function buildFlags(product: ProductInput): Flag[] {
  const flags: Flag[] = []
  if (product.holders !== null && product.holders <= LOW_HOLDERS_MAX) {
    flags.push({
      code: 'LOW_HOLDERS',
      text: `${product.holders} holders (flag at ${LOW_HOLDERS_MAX} or fewer): the liquidity is theoretical.`,
    })
  }
  if (product.redemptionBusinessDaysOnly) {
    flags.push({
      code: 'BUSINESS_DAYS_ONLY',
      text: 'Redemptions process on business days only, so there is no weekend exit.',
    })
  }
  if (product.dataStale) {
    flags.push({ code: 'STALE_DATA', text: 'At least one number is stale; see its date.' })
  }
  if (product.sourcesDisagree) {
    flags.push({ code: 'SOURCES_DISAGREE', text: 'Sources disagree on at least one number.' })
  }
  if (product.yield && product.twinYield && !comparableYields(product)) {
    flags.push({
      code: 'YIELD_NOT_COMPARABLE',
      text: 'Yields use different conventions or are not confirmed net of fees, so they are not ranked.',
    })
  }
  return flags
}

/** Verified benefits that can justify a lower yield. B3 counts only for retail personas. */
function benefits(product: ProductInput, persona: Persona): string[] {
  const out: string[] = []
  if (product.redeem24x7 === true) out.push('B1 24/7 redemption')
  if (product.collateralAccepted === true) out.push('B2 accepted as collateral')
  if (product.registeredFundOnChain && isRetail(persona)) {
    out.push('B3 registered fund with on-chain access')
  }
  return out
}

/**
 * Rules run in order; the first that applies decides the outcome.
 * R1 eligibility -> R2 minimum -> R3 cost without benefit -> R4 YES institution
 * -> R5 YES retail -> R6 default. Flags are computed independently of the outcome.
 */
export function computeVerdict(product: ProductInput, user: UserInput): Verdict {
  const { persona } = user
  const flags = buildFlags(product)
  const who = PERSONA_LABEL[persona]
  const base = { ruleVersion: RULE_VERSION, productId: product.id, persona, flags }

  // R1: eligibility gate
  if (!product.eligibility.includes(persona)) {
    return {
      ...base,
      outcome: 'CANNOT_BUY',
      headline: `CANNOT BUY for ${who}`,
      reasons: [
        {
          rule: 'R1_ELIGIBILITY',
          text: `${who} is not an allowed buyer of this product.`,
          inputs: { allowed: product.eligibility.join(', '), persona },
        },
      ],
    }
  }

  // R2: minimum barrier (only when the user supplied a budget)
  if (
    user.budgetUsd !== undefined &&
    product.minInUsd !== null &&
    user.budgetUsd < product.minInUsd
  ) {
    return {
      ...base,
      outcome: 'NO',
      headline: `NO for ${who}`,
      reasons: [
        {
          rule: 'R2_MINIMUM',
          text: 'The minimum to enter is above the amount available.',
          inputs: {
            minInUsd: product.minInUsd,
            minOutUsd: product.minOutUsd,
            budgetUsd: user.budgetUsd,
          },
        },
      ],
    }
  }

  const benefitList = benefits(product, persona)
  const cmp = comparableYields(product)

  // R3: net yield below the twin's, with no verified benefit
  if (cmp && cmp.product < cmp.twin && benefitList.length === 0) {
    return {
      ...base,
      outcome: 'NO',
      headline: `NO for ${who}`,
      reasons: [
        {
          rule: 'R3_COST_NO_BENEFIT',
          text: 'Net yield is below the traditional twin and no verified benefit offsets it.',
          inputs: {
            productYieldPct: cmp.product,
            twinYieldPct: cmp.twin,
            convention: cmp.convention,
            feePct: product.feePct,
          },
        },
      ],
    }
  }

  // R4: YES for an institution that needs 24/7 collateral
  if (
    isInstitution(persona) &&
    user.needsCollateral === true &&
    (product.redeem24x7 === true || product.collateralAccepted === true)
  ) {
    return {
      ...base,
      outcome: 'YES',
      headline: `YES for ${who} that needs 24/7 on-chain collateral`,
      reasons: [
        {
          rule: 'R4_YES_INSTITUTION',
          text: 'Eligible, a verified 24/7 benefit exists, and the minimum and fee are the only costs.',
          inputs: {
            benefits: benefitList.join('; '),
            minInUsd: product.minInUsd,
            feePct: product.feePct,
          },
        },
      ],
    }
  }

  // R5: YES for a retail persona buying a registered on-chain fund
  if (isRetail(persona) && product.registeredFundOnChain) {
    return {
      ...base,
      outcome: 'YES',
      headline: `YES for ${who} who wants a registered fund on-chain`,
      reasons: [
        {
          rule: 'R5_YES_RETAIL',
          text: 'Eligible, the minimum is low, and the product is a registered fund with on-chain access.',
          inputs: {
            minInUsd: product.minInUsd,
            holders: product.holders,
            feePct: product.feePct,
          },
        },
      ],
    }
  }

  // R6: default
  const outcome: Outcome = 'NO_CLEAR_EDGE'
  const reasons: Reason[] = [
    {
      rule: 'R6_DEFAULT',
      text: r6Text(product),
      inputs: {
        redeem24x7: product.redeem24x7,
        collateralAccepted: product.collateralAccepted,
        needsCollateral: user.needsCollateral ?? false,
      },
    },
  ]
  return { ...base, outcome, headline: `NO CLEAR EDGE for ${who}`, reasons }
}

function r6Text(product: ProductInput): string {
  const unknown: string[] = []
  if (product.redeem24x7 === null) unknown.push('24/7 redemption')
  if (product.collateralAccepted === null) unknown.push('collateral use')
  const base = 'No rule found a clear edge.'
  if (unknown.length === 0) return base + ' The benefits that were checked did not outweigh the cost.'
  return `${base} Not verified yet: ${unknown.join(' and ')}.`
}
