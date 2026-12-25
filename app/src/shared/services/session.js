/**
 * Staff sign-in against Supabase Auth (GoTrue), kept small on purpose: three requests (sign in, refresh, sign out) do not
 * need the whole supabase-js package. The session lives in localStorage so a reload keeps you signed in; the access token
 * is short-lived and renewed with the refresh token shortly before it expires or when the API answers 401.
 */
import { ApiError } from './apiClient.js'

const KEY = 'terralink.session'
const SKEW_SECONDS = 30

/**
 * What an invite or password-reset link carries. GoTrue sends the person back to the app with the tokens in the URL fragment
 * (never the query, so they are not sent to any server or logged): #access_token=...&refresh_token=...&type=invite.
 * A link that failed carries #error_code=otp_expired instead. Returns null when the fragment is neither.
 */
export function parseAuthFragment(hash) {
  const params = new URLSearchParams(String(hash ?? '').replace(/^#/, ''))
  if (params.get('error_code') || params.get('error')) {
    const expired = ['otp_expired', 'access_denied'].includes(params.get('error_code') ?? params.get('error'))
    return { error: expired ? 'This link has expired or was already used. Ask your admin to send a new one.' : 'This link did not work. Ask your admin to send a new one.' }
  }
  const accessToken = params.get('access_token')
  const refreshToken = params.get('refresh_token')
  if (!accessToken || !refreshToken || !['invite', 'recovery', 'signup', 'magiclink'].includes(params.get('type') ?? '')) return null
  return { access_token: accessToken, refresh_token: refreshToken, expires_in: Number(params.get('expires_in')) || 3600, type: params.get('type') }
}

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

  /**
   * Another tab of the same browser shares this session through storage. If it renewed it (or signed out) while this tab was
   * asleep, take what it stored instead of spending an old refresh token, which the server then refuses and which used to
   * sign every tab out.
   */
  function reload() {
    const stored = read()
    const changed = (stored?.refresh_token ?? null) !== (session?.refresh_token ?? null) || (stored?.access_token ?? null) !== (session?.access_token ?? null)
    if (!changed) return false
    session = stored
    listeners.forEach((listener) => listener(session))
    return true
  }

  /** One refresh at a time: two requests that both got a 401 must not spend the same refresh token twice. */
  function refresh() {
    if (!session) return Promise.resolve(false)
    // Another tab may already have renewed (or ended) the session: that is the answer, and no request is needed.
    if (reload()) return Promise.resolve(Boolean(session))
    refreshing ??= (async () => {
      const spent = session.refresh_token
      try {
        const response = await fetchImpl(`${root}/auth/v1/token?grant_type=refresh_token`, { method: 'POST', headers, body: JSON.stringify({ refresh_token: spent }) })
        if (!response.ok) {
          // The server refused this token. If another tab has stored a newer session meanwhile, use that. Only a token nobody
          // replaced, and that the server will never accept again, ends the session; a busy server (408, 429) or an error might
          // work next time, so the session is kept for those.
          if (reload() && session) return true
          const final = response.status >= 400 && response.status < 500 && ![408, 429].includes(response.status)
          if (final && session?.refresh_token === spent) keep(null)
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

  /** Start a session from the tokens of an invite link. */
  function adopt(tokens) {
    keep(fromToken(tokens))
  }

  /** The person chooses their own password (they arrived through an invite or reset link, so they are signed in). */
  async function setPassword(password) {
    if (!session) throw new ApiError('This link has expired. Ask your admin to send a new one.', { status: 401, code: 'no_session' })
    let response
    try {
      response = await fetchImpl(`${root}/auth/v1/user`, { method: 'PUT', headers: { ...headers, Authorization: `Bearer ${session.access_token}` }, body: JSON.stringify({ password }) })
    } catch {
      throw new ApiError('Could not be reached. Check your connection and try again.', { code: 'network' })
    }
    if (!response.ok) {
      const body = await response.json().catch(() => ({}))
      const weak = body.error_code === 'weak_password' || response.status === 422
      throw new ApiError(weak ? 'Choose a longer, less common password.' : 'The password could not be saved. Try again.', { status: response.status, code: 'password_failed' })
    }
  }

  /**
   * "I forgot my password": the server emails a link that signs the person in to choose a new one. It always answers the same
   * way, so this cannot be used to find out which emails have accounts.
   */
  async function recover(email, redirectTo) {
    try {
      await fetchImpl(`${root}/auth/v1/recover`, { method: 'POST', headers, body: JSON.stringify({ email, ...(redirectTo ? { redirect_to: redirectTo } : {}) }) })
    } catch {
      throw new ApiError('Could not be reached. Check your connection and try again.', { code: 'network' })
    }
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
    adopt,
    setPassword,
    recover,
    reload,
    accessToken: () => session?.access_token ?? null,
    isSignedIn: () => Boolean(session),
    expiresSoon: () => Boolean(session) && session.expires_at - SKEW_SECONDS <= now() / 1000,
    subscribe(listener) {
      listeners.add(listener)
      return () => listeners.delete(listener)
    },
  }
}
