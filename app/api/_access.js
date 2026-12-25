/**
 * Who may use the email functions. A file starting with an underscore is not a route on Vercel: this is a helper.
 *
 * - No TerraLink server connected (`API_URL` or `VITE_API_URL` unset): this is the public demo. The existing rules apply (the
 *   function is off unless ALLOW_PUBLIC_DEMO_EMAIL is true, and then it sends only to the listed recipients).
 * - A TerraLink server connected: only a signed-in project manager may send. The browser's sign-in token is checked against the
 *   server (GET /me), so the function never has to hold the server's signing secret, and a deactivated person stops working at once.
 */

const SEND_LIMIT = 20 // sends per person per minute
const WINDOW_MS = 60_000
const hits = new Map()

/** True when this caller has used up their sends for the minute. Kept in memory: it slows abuse, it is not a guarantee. */
export function overLimit(key, now = Date.now()) {
  const recent = (hits.get(key) ?? []).filter((at) => now - at < WINDOW_MS)
  if (recent.length >= SEND_LIMIT) {
    hits.set(key, recent)
    return true
  }
  hits.set(key, [...recent, now])
  if (hits.size > 5000) for (const [name, times] of hits) if (!times.some((at) => now - at < WINDOW_MS)) hits.delete(name)
  return false
}

export function resetLimits() {
  hits.clear()
}

function serverUrl(env) {
  return String(env.API_URL ?? env.VITE_API_URL ?? '').trim().replace(/\/+$/, '')
}

function callerAddress(req) {
  // Vercel sets x-real-ip itself; a value a visitor sent in x-forwarded-for is not trusted.
  return String(req.headers?.['x-real-ip'] ?? req.socket?.remoteAddress ?? 'unknown').slice(0, 64)
}

/** { mode: 'demo' } or { mode: 'server', ok, status, error, key }. `fetchImpl` is replaceable for tests. */
export async function authorize(req, env, fetchImpl = globalThis.fetch) {
  const base = serverUrl(env)
  if (!base) return { mode: 'demo', key: `ip:${callerAddress(req)}` }
  const header = String(req.headers?.authorization ?? '')
  const token = header.replace(/^Bearer\s+/i, '').trim()
  if (!token) return { mode: 'server', ok: false, status: 401, error: 'Sign in to send email.' }
  let me
  try {
    const response = await fetchImpl(`${base}/me`, { headers: { Authorization: `Bearer ${token}` } })
    if (!response.ok) return { mode: 'server', ok: false, status: 401, error: 'Your sign-in is not valid. Sign in again.' }
    me = await response.json()
  } catch {
    return { mode: 'server', ok: false, status: 503, error: 'TerraLink could not check your sign-in just now. Try again in a moment.' }
  }
  if (me?.role !== 'manager') return { mode: 'server', ok: false, status: 403, error: 'Only the project manager can send email from here.' }
  return { mode: 'server', ok: true, key: `member:${me.id}` }
}
