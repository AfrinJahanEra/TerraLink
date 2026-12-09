/**
 * Staff sign-in against Supabase Auth (GoTrue), kept small on purpose: three requests (sign in, refresh, sign out) do not
 * need the whole supabase-js package. The session lives in localStorage so a reload keeps you signed in; the access token
 * is short-lived and renewed with the refresh token shortly before it expires or when the API answers 401.
 */
import { ApiError } from './apiClient.js'

const KEY = 'terralink.session'
const SKEW_SECONDS = 30

export function createSession({ supabaseUrl, anonKey, storage, fetchImpl = (...args) => fetch(...args), now = () => Date.now() }) {
  const root = supabaseUrl.replace(/\/+$/, '')
  const listeners = new Set()
  let session = read()
  let refreshing = null

  function read() {
    try {
      const saved = JSON.parse(storage.getItem(KEY) ?? 'null')
      return saved?.access_token && saved?.refresh_token ? saved : null
    } catch {
      return null
    }
  }

  function keep(next) {
    session = next
    if (next) storage.setItem(KEY, JSON.stringify(next))
    else storage.removeItem(KEY)
    listeners.forEach((listener) => listener(session))
  }

  const headers = { apikey: anonKey, 'Content-Type': 'application/json' }

  function fromToken(body) {
    return { access_token: body.access_token, refresh_token: body.refresh_token, expires_at: body.expires_at ?? Math.floor(now() / 1000) + (body.expires_in ?? 3600) }
  }

  async function signIn(email, password) {
    let response
    try {
      response = await fetchImpl(`${root}/auth/v1/token?grant_type=password`, { method: 'POST', headers, body: JSON.stringify({ email, password }) })
    } catch {
      throw new ApiError('Sign-in could not be reached. Check your connection and try again.', { code: 'network' })
    }
    const body = await response.json().catch(() => ({}))
    if (!response.ok) {
      const invalid = response.status === 400 || response.status === 401 || body.error_code === 'invalid_credentials'
      throw new ApiError(invalid ? 'That email and password do not match.' : 'Sign-in failed. Try again in a moment.', { status: response.status, code: 'sign_in_failed' })
    }
    keep(fromToken(body))
    return session
  }

  /** One refresh at a time: two requests that both got a 401 must not spend the same refresh token twice. */
  function refresh() {
    if (!session) return Promise.resolve(false)
    refreshing ??= (async () => {
      try {
        const response = await fetchImpl(`${root}/auth/v1/token?grant_type=refresh_token`, { method: 'POST', headers, body: JSON.stringify({ refresh_token: session.refresh_token }) })
        if (!response.ok) {
          // A refused refresh token will never work again; a server error might, so keep the session for those.
          if (response.status >= 400 && response.status < 500) keep(null)
          return false
        }
        keep(fromToken(await response.json()))
        return true
      } catch {
        return false
      } finally {
        refreshing = null
      }
    })()
    return refreshing
  }

  async function signOut() {
    const token = session?.access_token
    keep(null)
    if (!token) return
    // Best effort: the local session is already gone, so a failure here only leaves a refresh token to expire.
    await fetchImpl(`${root}/auth/v1/logout`, { method: 'POST', headers: { ...headers, Authorization: `Bearer ${token}` } }).catch(() => undefined)
  }

  return {
    signIn,
    signOut,
    refresh,
    accessToken: () => session?.access_token ?? null,
    isSignedIn: () => Boolean(session),
    expiresSoon: () => Boolean(session) && session.expires_at - SKEW_SECONDS <= now() / 1000,
    subscribe(listener) {
      listeners.add(listener)
      return () => listeners.delete(listener)
    },
  }
}
