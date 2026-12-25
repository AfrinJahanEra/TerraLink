/**
 * The one API client and session for the running app. `apiMode` is off unless VITE_API_URL is set, and then the app is
 * exactly what it was before: its data lives in this browser (and the local data server in dev).
 */
import { createApiClient } from './apiClient'
import { createServerPhotos } from './serverPhotos'
import { createSession } from './session'

const env = import.meta.env
const clean = (value) => (typeof value === 'string' ? value.trim() : '')

export const API_URL = clean(env.VITE_API_URL)
export const apiMode = Boolean(API_URL)

export const session = createSession({
  supabaseUrl: clean(env.VITE_SUPABASE_URL),
  anonKey: clean(env.VITE_SUPABASE_ANON_KEY),
  storage: window.localStorage,
})

// Another tab of this browser signed in, renewed or signed out: follow it, so a tab that slept does not spend an old token.
if (typeof window !== 'undefined') {
  window.addEventListener('storage', (event) => {
    if (event.key === null || event.key === 'terralink.session') session.reload()
  })
}

export const api = createApiClient({
  baseUrl: API_URL || '/api/v1',
  getToken: session.accessToken,
  refresh: session.refresh,
  onSignedOut: () => void session.signOut(),
})

/** Photos on the server (API mode). Large originals are shrunk in the browser first, as the local demo always did. */
export const serverPhotos = createServerPhotos({
  api,
  isSignedIn: session.isSignedIn,
  shrink: (file) => import('./photoStore').then((store) => store.compressImage(file)),
})
