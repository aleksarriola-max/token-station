import { useEffect, useState } from 'react'

export async function readJson<T>(url: string, signal: AbortSignal): Promise<T> {
  const response = await fetch(url, { signal })
  if (!response.ok) throw new Error(`HTTP ${response.status}`)
  return response.json()
}

export function useJson<T>(url: string) {
  const [result, setResult] = useState<{ url: string; data?: T; error?: string }>()
  useEffect(() => {
    const controller = new AbortController()
    readJson<T>(url, controller.signal)
      .then(data => { if (!controller.signal.aborted) setResult({ url, data }) })
      .catch(error => { if (!controller.signal.aborted) setResult({ url, error: String(error.message ?? error) }) })
    return () => controller.abort()
  }, [url])
  return result?.url === url ? result : undefined
}
