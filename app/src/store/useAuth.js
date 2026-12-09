import { useCallback, useEffect, useState } from 'react'
import { api, apiMode, session } from '@/shared/services/api'
import { ROLES } from '@/domain/roles'

const NOT_ON_TEAM = 'Your email is not on the TerraLink team. Ask your admin to add you.'
const UNSUPPORTED_ROLE = 'This account is an administrator account. The admin screens are not in the app yet; ask the project manager.'

const signedOut = (notice = '') => ({ status: 'signedOut', me: null, notice })

/**
 * Asks the server who the current session is. GET /me also applies the team gate: a valid login that is not on the team
 * gets a 403, and that person is signed out with a plain message.
 */
async function resolveMe() {
  try {
    const me = await api.get('/me')
    if (!ROLES[me.role]) {
      await session.signOut()
      return signedOut(UNSUPPORTED_ROLE)
    }
    return { status: 'ready', me, notice: '' }
  } catch (error) {
    if (error.status === 403) {
      await session.signOut()
      return signedOut(NOT_ON_TEAM)
    }
    if (error.status === 401) return signedOut()
    // Not signed out: the server is just unreachable (or failed). Keep the session and let the person retry.
    return { status: 'offline', me: null, notice: error.code === 'network' ? error.message : 'TerraLink could not load your account. Try again.' }
  }
}

/**
 * Who is signed in, when the app runs against the TerraLink API. The sign-in itself is Supabase's; the person, their role and
 * their permissions come from GET /me. Without VITE_API_URL this does nothing, and the app keeps choosing a demo role as before.
 */
export function useAuth() {
  const [state, setState] = useState(() => (apiMode && session.isSignedIn() ? { status: 'loading', me: null, notice: '' } : signedOut()))

  useEffect(() => {
    if (!apiMode) return undefined
    let cancelled = false
    // Someone else's tab signing out, or a refresh the server refused, ends this session too.
    const stop = session.subscribe((next) => {
      if (!next) setState((current) => (current.status === 'signedOut' ? current : signedOut()))
    })
    if (session.isSignedIn()) {
      resolveMe().then((next) => {
        if (!cancelled) setState(next)
      })
    }
    return () => {
      cancelled = true
      stop()
    }
  }, [])

  /** Resolves to the person, or null when the team gate or the role said no (the notice says why). */
  const signIn = useCallback(async (email, password) => {
    await session.signIn(email, password)
    setState({ status: 'loading', me: null, notice: '' })
    const next = await resolveMe()
    setState(next)
    return next.me
  }, [])

  const retry = useCallback(async () => {
    setState({ status: 'loading', me: null, notice: '' })
    setState(await resolveMe())
  }, [])
  const signOut = useCallback(() => session.signOut(), [])
  const dismissNotice = useCallback(() => setState((current) => ({ ...current, notice: '' })), [])

  return { ...state, signIn, signOut, retry, dismissNotice }
}
