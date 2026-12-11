import { useEffect, useRef, useState } from 'react'
import { recovery, reviewRequest } from './reviewFetch'

function workspaceUrl(id?: string) {
  const url = new URL(location.href)
  if (id) url.searchParams.set('recovery', id)
  else url.searchParams.delete('recovery')
  return url.pathname + url.search + url.hash
}

export function WorkspaceBackup() {
  const [busy, setBusy] = useState(false)
  const [message, setMessage] = useState('')
  const [error, setError] = useState('')
  const recoveredLink = useRef<HTMLAnchorElement>(null)
  const [restored, setRestored] = useState<{workspace: string; audits: number}>()

  useEffect(() => {
    if (restored) recoveredLink.current?.focus()
  }, [restored])

  async function download() {
    setBusy(true)
    setMessage('')
    setError('')
    try {
      const { backup } = await reviewRequest<{backup: string}>('/api/workspace-backup')
      const url = URL.createObjectURL(new Blob([backup], {type: 'application/json'}))
      const link = document.createElement('a')
      link.href = url
      link.download = 'token-station-workspace.json'
      link.click()
      setTimeout(() => URL.revokeObjectURL(url), 1000)
      setMessage('Workspace backup prepared.')
    } catch (error) {
      setError(String(error))
    } finally {
      setBusy(false)
    }
  }

  async function restore(form: HTMLFormElement) {
    setRestored(undefined)
    setMessage('')
    setError('')
    const file = new FormData(form).get('backup')
    if (!(file instanceof File) || !file.size || file.size > 16_000_000) {
      setError('Choose a JSON backup up to 16 MB.')
      return
    }
    setBusy(true)
    try {
      const result = await reviewRequest<{workspace: string; audits: number}>('/api/workspace-restore',
        {method: 'POST', body: JSON.stringify({backup: await file.text()})})
      setRestored(result)
      setMessage(`Restored ${result.audits} saved ${result.audits === 1 ? "audit" : "audits"} in a separate workspace.`)
    } catch (error) {
      setError(String(error))
    } finally {
      setBusy(false)
    }
  }

  return <details className="workspace-backup">
    <summary>Workspace backup and recovery</summary>
    {recovery && <p>Recovered workspace. <a href={workspaceUrl()}>Return to main workspace</a></p>}
    <p>Keep the backup on your device. Restoring a copy opens a separate local workspace.</p>
    <button type="button" disabled={busy} onClick={() => void download()}>Download workspace backup</button>
    <form onSubmit={event => {
      event.preventDefault()
      void restore(event.currentTarget)
    }}>
      <label>Workspace backup file<input type="file" name="backup" accept=".json,application/json"
        aria-describedby="workspace-backup-error" disabled={busy} required /></label>
      <button disabled={busy}>Restore into a separate workspace</button>
    </form>
    <p role="status">{busy ? "Processing workspace…" : message}</p>
    <p id="workspace-backup-error" role="alert">{error}</p>
    {restored && <a ref={recoveredLink} href={workspaceUrl(restored.workspace)}>Open recovered workspace</a>}
  </details>
}
