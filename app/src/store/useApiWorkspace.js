import { useCallback, useEffect, useRef, useState } from 'react'
import { api } from '@/shared/services/api'
import { adminShape, createWorkspaceSync, EMPTY_WORKSPACE, loadPublic, publicShape } from './workspaceSync'

const POLL_MS = 4000
const PUBLIC_POLL_MS = 15000

/**
 * The workspace when the app runs against the TerraLink API, refreshed every few seconds, on focus, and right after each change.
 * It is never written to browser storage, so a shared computer keeps nothing once the person signs out.
 *
 * Three views, by who is asking: staff read GET /workspace (already scoped to what their role may see); the admin reads the team
 * list only (the server refuses the admin the programme's records); a resident who is not signed in reads the public lakes and
 * reports, and their own reports' stages by the tracking tokens saved in this browser (`publicOwn`, null when not public).
 * Changes are not dispatched here: each action calls its own endpoint and then `refresh`.
 */
export function useApiWorkspace({ enabled, admin = false, publicOwn = null }) {
  const [state, setState] = useState({ workspace: EMPTY_WORKSPACE, loaded: false, error: null })
  const sync = useRef(null)
  const publicMode = publicOwn !== null
  // A new report sent from this browser restarts the sync; the same list must not.
  const ownKey = publicOwn ? JSON.stringify(publicOwn) : '[]'

  useEffect(() => {
    if (!enabled) return undefined
    const own = JSON.parse(ownKey)
    const current = createWorkspaceSync({
      api,
      ...(admin ? { path: '/team', shape: adminShape } : {}),
      ...(publicMode ? { load: () => loadPublic(api, own), shape: publicShape } : {}),
      onData: (workspace) => setState((previous) => ({ ...previous, workspace, loaded: true })),
      onError: (error) => setState((previous) => (previous.error === error ? previous : { ...previous, error })),
    })
    sync.current = current
    void current.refresh()
    const poll = () => void current.refresh()
    // A tab nobody is looking at does not need a request every few seconds; it catches up the moment it is shown again.
    const onTimer = () => { if (document.visibilityState !== 'hidden') poll() }
    const onVisible = () => { if (document.visibilityState === 'visible') poll() }
    const timer = window.setInterval(onTimer, publicMode ? PUBLIC_POLL_MS : POLL_MS)
    window.addEventListener('focus', poll)
    document.addEventListener('visibilitychange', onVisible)
    return () => {
      current.stop()
      sync.current = null
      window.clearInterval(timer)
      window.removeEventListener('focus', poll)
      document.removeEventListener('visibilitychange', onVisible)
      // Whatever the last view showed (a signed-out manager's tasks) must not linger for the next one.
      setState({ workspace: EMPTY_WORKSPACE, loaded: false, error: null })
    }
  }, [admin, enabled, publicMode, ownKey])

  const refresh = useCallback(() => sync.current?.refreshNow() ?? Promise.resolve(false), [])
  return { workspace: state.workspace, loaded: state.loaded, error: state.error, refresh }
}
