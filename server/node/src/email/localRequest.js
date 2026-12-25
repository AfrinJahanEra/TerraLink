const LOCAL_HOSTS = new Set(['localhost', '127.0.0.1', '[::1]'])

/**
 * Whether a request came from TerraLink itself, open in a browser on this computer. The local backend has no login and can
 * send mail from the owner's account, so another device on the network, or another website open in the same browser, is
 * refused. JSON is required because a page on another site cannot send it without asking the server first.
 */
export function isLocalAppRequest(req) {
  const address = String(req.socket?.remoteAddress ?? '').replace(/^::ffff:/, '')
  if (address !== '::1' && !address.startsWith('127.')) return false
  const host = String(req.headers.host ?? '').toLowerCase()
  if (!LOCAL_HOSTS.has(host.replace(/:\d+$/, ''))) return false
  if (!String(req.headers['content-type'] ?? '').toLowerCase().startsWith('application/json')) return false
  const { origin } = req.headers
  if (!origin) return true
  try {
    return new URL(origin).host === host
  } catch {
    return false
  }
}
