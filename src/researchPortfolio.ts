/** Parses a non-negative dollar input without binary floating-point summation. */
export function inputCents(value: string): number | null {
  if (!/^(?:\d+(?:\.\d{0,2})?|\.\d{1,2})$/.test(value)) return null
  const [dollars, fraction = ''] = value.split('.')
  const cents = Number(dollars) * 100 + Number(fraction.padEnd(2, '0'))
  return Number.isSafeInteger(cents) ? cents : null
}

export function portfolioExposure(
  positions: { cents: number; weightBps: number | null }[],
  budgetCents: number,
  limitBps: number,
) {
  // Keep the numerator in cent-basis-points until after the policy decision.
  let disclosed = 0n
  let unreported = 0n
  for (const { cents, weightBps } of positions) {
    if (weightBps == null) unreported += BigInt(cents)
    else disclosed += BigInt(cents) * BigInt(weightBps)
  }
  const maximum = disclosed + unreported * 10_000n
  const limit = BigInt(budgetCents) * BigInt(limitBps)
  return {
    knownDollars: Number(disclosed) / 1_000_000,
    maximumDollars: Number(maximum) / 1_000_000,
    unreportedDollars: Number(unreported) / 100,
    status: disclosed > limit ? 'above' : maximum > limit ? 'uncertain' : 'within',
  } as const
}
