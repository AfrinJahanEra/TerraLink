import { useCallback, useEffect, useRef, useState } from 'react'
import { api } from '@/shared/services/api'
import { adminShape, createWorkspaceSync, EMPTY_WORKSPACE } from './workspaceSync'

const POLL_MS = 4000

/**
 * The workspace when the app runs against the TerraLink API: read from GET /workspace (already scoped to what this person
 * may see) and refreshed every few seconds, on focus, and right after each change. It is never written to browser storage,
 * so a shared computer keeps nothing once the person signs out. Changes are not dispatched here: each action calls its own
 * endpoint and then `refresh`.
 */
export function useApiWorkspace({ enabled, admin = false }) {
  const [state, setState] = useState({ workspace: EMPTY_WORKSPACE, loaded: false, error: null })
  const sync = useRef(null)

  useEffect(() => {
    if (!enabled) {
      // Signed out: drop everything the last person could see.
      setState({ workspace: EMPTY_WORKSPACE, loaded: false, error: null }) // eslint-disable-line react-hooks/set-state-in-effect
      return undefined
    }
    const current = createWorkspaceSync({
      api,
      ...(admin ? { path: '/team', shape: adminShape } : {}),
      onData: (workspace) => setState((previous) => ({ ...previous, workspace, loaded: true })),
      onError: (error) => setState((previous) => (previous.error === error ? previous : { ...previous, error })),
    })
    sync.current = current
    void current.refresh()
    const poll = () => void current.refresh()
    const onVisible = () => { if (document.visibilityState === 'visible') poll() }
    const timer = window.setInterval(poll, POLL_MS)
    window.addEventListener('focus', poll)
    document.addEventListener('visibilitychange', onVisible)
    return () => {
      current.stop()
      sync.current = null
      window.clearInterval(timer)
      window.removeEventListener('focus', poll)
      document.removeEventListener('visibilitychange', onVisible)
    }
  }, [admin, enabled])

  const refresh = useCallback(() => sync.current?.refreshNow() ?? Promise.resolve(false), [])
  return { workspace: state.workspace, loaded: state.loaded, error: state.error, refresh }
}
