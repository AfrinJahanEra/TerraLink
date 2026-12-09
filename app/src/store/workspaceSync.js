/**
 * Keeps one copy of GET /workspace fresh. No React in here, so it is tested on its own.
 *
 * The server answers 304 when nothing changed (the ETag matches), so polling is cheap. Two rules keep the screen honest:
 * a response that was asked for before a newer one was applied is dropped (requests can finish out of order), and a failed
 * poll keeps showing the last good copy instead of blanking the app.
 */
export const EMPTY_WORKSPACE = {
  siteUpdates: {},
  decisions: {},
  tasks: [],
  teamMembers: [],
  siteBudgets: {},
  expenses: [],
  meetings: [],
  communityReports: [],
  comparisons: [],
  notificationLogs: [],
  customSites: [],
}

/** The server sends every key; this only guards against an older server that lacks one. */
export function fromServer(data) {
  return { ...EMPTY_WORKSPACE, ...data }
}

export function createWorkspaceSync({ api, onData, onError }) {
  let etag = null
  let asked = 0
  let applied = 0
  let stopped = false

  async function refresh() {
    if (stopped) return false
    asked += 1
    const mine = asked
    try {
      const result = await api.request('GET', '/workspace', { headers: etag ? { 'If-None-Match': etag } : {} })
      if (stopped) return false
      if (mine < applied) return false // a later request already showed newer data
      applied = mine
      if (result.status === 304) {
        onError?.(null)
        return false
      }
      etag = result.etag
      onData(fromServer(result.data))
      onError?.(null)
      return true
    } catch (error) {
      if (!stopped) onError?.(error)
      return false
    }
  }

  return {
    refresh,
    /** After the person changes something: ask again at once, whatever the ETag says. */
    refreshNow() {
      etag = null
      return refresh()
    },
    stop() {
      stopped = true
    },
  }
}
