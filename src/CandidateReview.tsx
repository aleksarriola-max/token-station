import { reviewFetch } from './reviewFetch'
import { useCallback, useEffect, useState, type FormEvent } from 'react'

interface Publication {
  id: string
  fund: string
  as_of: string
  source: string
  positions: Record<string, number>
}
interface Candidate extends Publication {
  coverage: string
  document: string
  prior: Publication | null
}

export function CandidateReview({ onDecision, expanded = false }: { onDecision: () => void; expanded?: boolean }) {
  const [items, setItems] = useState<Candidate[]>([])
  const [message, setMessage] = useState('')
  const [busy, setBusy] = useState(false)
  const refresh = useCallback(async () => {
    try {
      const response = await reviewFetch('/api/candidates')
      if (!response.ok) throw new Error('Could not load pending publications.')
      const body = await response.json()
      setItems(body.candidates)
    } catch { setMessage('Could not load pending publications.') }
  }, [])
  // Refresh updates state after the network request settles.
  // oxlint-disable-next-line react/set-state-in-effect
  useEffect(() => { void refresh() }, [refresh])
  async function submit(event: FormEvent<HTMLFormElement>, item: Candidate) {
    event.preventDefault()
    const fields = new FormData(event.currentTarget)
    setBusy(true)
    try {
      const response = await reviewFetch('/api/candidates/decision', {
        method: 'POST', headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ id: item.id, decision: fields.get('decision'), reviewer: fields.get('reviewer'),
          reason: fields.get('reason'), supersedes: item.prior?.id ?? '' }),
      })
      const body = await response.json()
      if (!response.ok) throw new Error(body.error)
      setMessage('Decision recorded: ' + body.status + (body.result ? ' · Audits revised: ' + body.result.revised.length : ''))
      await refresh()
      onDecision()
    } catch (error) { setMessage(error instanceof Error ? error.message : 'Decision failed.') }
    finally { setBusy(false) }
  }
  return <details open={expanded || undefined}><summary>Publication review ({items.length} pending)</summary>
    <button type="button" onClick={() => void refresh()}>Refresh publications</button>
    <p role="status">{message}</p>
    {items.map(item => <form key={item.id} onSubmit={event => void submit(event, item)}>
      <h3>{item.fund.toUpperCase()} · {item.as_of}</h3>
      <p><a href={item.source}>Candidate source</a> · {item.coverage}</p>
      {item.prior && <p>Publication already accepted for this cutoff · <a href={item.prior.source}>Current source</a></p>}
      <table><thead><tr><th>Underlying</th><th>Current publication</th><th>Candidate</th></tr></thead>
        <tbody>{Array.from(new Set([...Object.keys(item.prior?.positions ?? {}), ...Object.keys(item.positions)])).map(key =>
          <tr key={key}><td>{key.toUpperCase()}</td>
            <td>{item.prior?.positions[key] === undefined ? 'Unreported' : item.prior.positions[key] / 100 + '%'}</td>
            <td>{item.positions[key] === undefined ? 'Omitted' : item.positions[key] / 100 + '%'}</td></tr>)}</tbody></table>
      <details><summary>Submitted source rows</summary><pre>{item.document}</pre></details>
      <label>Reviewer<input name="reviewer" required /></label>
      <label>Decision rationale<input name="reason" required /></label>
      <label>Decision<select name="decision" defaultValue="" required><option value="">Choose a decision</option>
        <option value="accept">{item.prior ? 'Accept as correction' : 'Accept publication'}</option>
        <option value="reject">Reject candidate</option></select></label>
      <button disabled={busy}>Record decision</button>
    </form>)}
  </details>
}
