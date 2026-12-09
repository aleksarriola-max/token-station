// One plain-language sentence under each verdict. Built only from the rule that fired and its inputs.
import { PERSONAS, usd, type VerdictDto } from './api'

const label = (id: string) => PERSONAS.find(p => p.id === id)?.label ?? id.replace(/_/g, ' ')
const num = (v: unknown) => (typeof v === 'number' ? v : null)

export function plainLine(v: VerdictDto, eligibility: string[], o: { personaLabel: string; institution: boolean; needsCollateral: boolean }): string {
  const r = v.reasons[0]
  const i = r?.inputs ?? {}
  switch (r?.rule) {
    case 'R1_ELIGIBILITY': {
      const who = eligibility.length ? `It is open to: ${eligibility.map(label).join(', ')}.` : 'Who may buy it is not established yet.'
      return `As a ${o.personaLabel}, you cannot buy this directly. ${who} A plain Treasury ETF such as SGOV is open to anyone with a brokerage account.`
    }
    case 'R2_MINIMUM':
      return `The minimum to enter is ${usd(num(i.minInUsd) ?? 0)}, above your budget of ${usd(num(i.budgetUsd) ?? 0)}.`
    case 'R3_COST_NO_BENEFIT':
      return `After fees it yields about ${i.productYieldPct}% against ${i.twinYieldPct}% for SGOV, and no verified benefit makes up the difference.`
    case 'R4_YES_INSTITUTION':
      {
        const min = num(i.minInUsd), fee = num(i.feePct)
        const costs = [min !== null ? `the ${usd(min)} minimum` : null, fee !== null ? `a ${fee}% yearly fee` : 'a fee we have not established yet'].filter(Boolean).join(' and ')
        return `You said you need 24/7 on-chain collateral, and a verified 24/7 benefit exists. The costs are ${costs}.`
      }
    case 'R5_YES_RETAIL':
      return 'It is a registered fund you can hold on-chain at a low minimum. Check the flags below before relying on weekend access.'
    default: {
      const tip = o.institution && !o.needsCollateral ? ' If you need 24/7 on-chain collateral, tick that box to see whether it changes the result.' : ''
      return `Nothing here clearly beats the plain Treasury ETF for you.${tip}`
    }
  }
}
