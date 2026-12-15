import type { Place, Plan, PlanInput } from './types'

// Empty in development (Vite proxies /api); the Render URL in production.
const API_BASE = (import.meta.env.VITE_API_BASE ?? '').replace(/\/$/, '')

export class ApiError extends Error {}

async function readError(resp: Response): Promise<string> {
  try {
    const body = await resp.json()
    if (typeof body.detail === 'string') return body.detail
    // DRF validation errors: { field: ["message"] } or { non_field_errors: [...] }
    const first = Object.entries(body)[0]
    if (first) {
      const [field, msgs] = first
      const msg = Array.isArray(msgs) ? msgs[0] : JSON.stringify(msgs)
      return field === 'non_field_errors' ? String(msg) : `${field}: ${msg}`
    }
  } catch {
    /* fall through */
  }
  return `Request failed (HTTP ${resp.status})`
}

export async function fetchPlan(input: PlanInput, signal?: AbortSignal): Promise<Plan> {
  const resp = await fetch(`${API_BASE}/api/plan`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(input),
    signal,
  })
  if (!resp.ok) throw new ApiError(await readError(resp))
  return resp.json()
}

export async function searchPlaces(query: string, signal?: AbortSignal): Promise<Place[]> {
  const resp = await fetch(`${API_BASE}/api/geocode?q=${encodeURIComponent(query)}`, { signal })
  if (!resp.ok) throw new ApiError(await readError(resp))
  return (await resp.json()).results
}

// The free Render plan sleeps when idle. Pinging on page load starts the
// server waking up while the user is still typing.
export async function wakeServer(): Promise<boolean> {
  try {
    const resp = await fetch(`${API_BASE}/api/health`)
    return resp.ok
  } catch {
    return false
  }
}
