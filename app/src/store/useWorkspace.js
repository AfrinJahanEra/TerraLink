import { apiMode } from '@/shared/services/api'
import { useApiWorkspace } from './useApiWorkspace'
import { useSharedWorkspace } from './useSharedWorkspace'

/** Local mode: this browser's workspace (and the local data server's copy in dev), changed by dispatching reducer actions. */
function useLocalWorkspace(options) {
  const [workspace, dispatch] = useSharedWorkspace(options)
  return { workspace, dispatch, refresh: async () => true, loaded: true, error: null }
}

let warned = false
/** API mode: the server owns the data. Anything still dispatching a reducer action here has not been moved to its endpoint. */
function useServerWorkspace({ enabled, admin, publicOwn }) {
  const { workspace, loaded, error, refresh } = useApiWorkspace({ enabled, admin, publicOwn })
  const dispatch = (action) => {
    if (warned) return
    warned = true
    console.warn(`[terralink] "${action.type}" was dispatched in API mode, where changes go to the server instead.`)
  }
  return { workspace, dispatch, refresh, loaded, error }
}

/**
 * One shape for both modes: { workspace, dispatch, refresh, loaded, error }. `apiMode` never changes while the app runs,
 * so choosing the hook once at module level keeps the order of hooks the same on every render.
 */
export const useWorkspace = apiMode ? useServerWorkspace : useLocalWorkspace
