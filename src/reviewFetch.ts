const local = ['localhost', '127.0.0.1'].includes(location.hostname)
export const issuerExample = new URLSearchParams(location.search).get("example") === "issuer"
export const replay = issuerExample || new URLSearchParams(location.search).get("example") === "ousg"
export const browserReviews = replay || !local || new URLSearchParams(location.search).has('browser-reviews')
export const recovery = new URLSearchParams(location.search).get('recovery') ?? ''
export const demoRun = new URLSearchParams(location.search).get('demoRun') ?? ''
let worker: Worker | undefined
let nextId = 0
const pending = new Map<number, { resolve: (data: unknown) => void; reject: (error: Error) => void }>()

export async function reviewFetch(path: string, options?: RequestInit): Promise<Response> {
  if (!browserReviews) return fetch(path, options)
  if (!worker) {
    const workerUrl = new URL('/review-worker.js', location.origin)
    if (replay) {
      workerUrl.searchParams.set('example', issuerExample ? 'issuer' : 'ousg')
      workerUrl.searchParams.set('demoRun', demoRun)
    } else if (recovery) {
      workerUrl.searchParams.set('recovery', recovery)
    }
    worker = new Worker(workerUrl, { type: 'module' })
    worker.onmessage = ({data}) => {
      const waiting = pending.get(data.id)
      pending.delete(data.id)
      if (data.error) waiting?.reject(new Error(data.error))
      else waiting?.resolve(data.result)
    }
    worker.onerror = () => {
      for (const request of pending.values()) request.reject(new Error('Browser review engine could not start.'))
      pending.clear()
      worker?.terminate()
      worker = undefined
    }
  }
  const url = new URL(path, location.origin)
  const args = options?.body ? JSON.parse(String(options.body)) : Object.fromEntries(url.searchParams)
  const id = nextId++
  const data = await new Promise((resolve, reject) => {
    pending.set(id, { resolve, reject })
    worker!.postMessage({ id, method: options?.method ?? 'GET', path: url.pathname, args })
  })
  return Response.json(data)
}

/** JSON request through the review engine (browser worker or server); throws with the service's own message. */
export async function reviewRequest<T>(path: string, options?: RequestInit): Promise<T> {
  const response = await reviewFetch(path, options)
  if (!response.headers.get('content-type')?.includes('application/json')) {
    throw new Error('The Relate review service is unavailable.')
  }
  const payload = await response.json()
  if (!response.ok) throw new Error(payload.error ?? 'Could not load the review.')
  return payload
}
