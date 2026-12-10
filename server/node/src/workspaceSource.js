/**
 * Where the Discord bot reads the workspace from. With the TerraLink API (TERRALINK_API_URL and
 * WORKSPACE_SERVICE_TOKEN) it asks `GET /service/workspace`, which holds no personal details; without them it reads the
 * file the local demo saves. Both give `{ rev, data }`, so the bot does not care which it is.
 */
import fs from 'node:fs'

export const usesApi = (env) => Boolean(env.TERRALINK_API_URL?.trim() && env.WORKSPACE_SERVICE_TOKEN?.trim())

export function fileSource(file) {
  return {
    /** Null until the app has saved once. */
    async read() {
      try {
        const saved = JSON.parse(fs.readFileSync(file, 'utf8'))
        return saved?.data ? { rev: saved.rev, data: saved.data } : null
      } catch {
        return null
      }
    },
  }
}

export function apiSource({ apiUrl, token, fetchImpl = (...args) => fetch(...args) }) {
  const url = `${apiUrl.trim().replace(/\/+$/, '')}/service/workspace`
  let last = null
  return {
    /** An unchanged workspace costs a 304; the last copy is returned for it. Throws when the API cannot be read. */
    async read() {
      const headers = { Authorization: `Bearer ${token.trim()}`, ...(last ? { 'If-None-Match': last.rev } : {}) }
      const response = await fetchImpl(url, { headers, signal: AbortSignal.timeout(10_000) })
      if (response.status === 304) return last
      if (!response.ok) throw new Error(`The TerraLink API answered ${response.status}. Check WORKSPACE_SERVICE_TOKEN on both sides.`)
      last = { rev: response.headers.get('etag'), data: await response.json() }
      return last
    },
  }
}
