/**
 * The client for the TerraLink API (server/app). Everything the app asks of the server goes through here so the sign-in
 * header, the refresh on an expired session and the error shape are handled in one place.
 *
 * It takes its collaborators as arguments (no `import.meta.env`, no globals), so it runs the same in the browser and in
 * the Node tests next to it.
 */
export class ApiError extends Error {
  constructor(message, { status = 0, code = 'error', details = null } = {}) {
    super(message)
    this.name = 'ApiError'
    this.status = status
    this.code = code
    this.details = details
  }
}

const RENEWAL_MESSAGE = 'Your sign-in could not be renewed just now. Try again in a moment.'
const NETWORK_MESSAGE = 'TerraLink could not be reached. Check your connection and try again.'

/**
 * @param {object} options
 * @param {string} options.baseUrl API root, e.g. http://127.0.0.1:8000/api/v1
 * @param {() => string | null} options.getToken the current access token, if signed in
 * @param {() => Promise<boolean>} [options.refresh] gets a new access token; true if it worked
 * @param {() => void} [options.onSignedOut] called when the session cannot be saved
 * @param {typeof fetch} [options.fetchImpl]
 */
export function createApiClient({ baseUrl, getToken, refresh, onSignedOut, fetchImpl = (...args) => fetch(...args) }) {
  const root = baseUrl.replace(/\/+$/, '')

  async function send(method, path, { body, headers = {}, signal, cache = 'no-store' } = {}) {
    const token = getToken()
    // A FormData body (a photo upload) is sent as it is: the browser sets its multipart boundary itself.
    const form = typeof FormData !== 'undefined' && body instanceof FormData
    const init = {
      method,
      signal,
      cache,
      headers: {
        Accept: 'application/json',
        ...(body !== undefined && !form ? { 'Content-Type': 'application/json' } : {}),
        ...(token ? { Authorization: `Bearer ${token}` } : {}),
        ...headers,
      },
      ...(body !== undefined ? { body: form ? body : JSON.stringify(body) } : {}),
    }
    try {
      return await fetchImpl(`${root}${path}`, init)
    } catch (error) {
      if (error?.name === 'AbortError') throw error
      throw new ApiError(NETWORK_MESSAGE, { code: 'network' })
    }
  }

  /** Resolves `{ status, data, etag }`. A 304 has no data. Any other failure throws an ApiError with the server's message. */
  async function request(method, path, options = {}) {
    let response = await send(method, path, options)
    // The token was refused. Renewing it can fail for a reason that will pass (the sign-in service is busy or unreachable); the
    // session is then kept, and this is a "try again", not a reason to sign the person out and lose what they were typing.
    let renewalFailedForNow = false
    if (response.status === 401 && refresh) {
      if (await refresh()) response = await send(method, path, options)
      else if (getToken?.()) renewalFailedForNow = true
    }
    if (renewalFailedForNow && response.status === 401) throw new ApiError(RENEWAL_MESSAGE, { code: 'network' })
    if (response.status === 304) return { status: 304, data: null, etag: response.headers.get('ETag') }
    // A file (a photo): its bytes are the answer. Errors are still JSON, read below.
    if (options.blob && response.ok) return { status: response.status, data: await response.blob(), etag: null }
    const text = await response.text()
    let data
    try {
      data = text ? JSON.parse(text) : null
    } catch {
      data = null
    }
    if (!response.ok) {
      if (response.status === 401) onSignedOut?.()
      const failure = data?.error
      throw new ApiError(failure?.message ?? 'The request failed.', {
        status: response.status,
        code: failure?.code ?? 'error',
        details: failure?.details ?? null,
      })
    }
    return { status: response.status, data, etag: response.headers.get('ETag') }
  }

  const call = async (method, path, body, headers) => (await request(method, path, { body, headers })).data

  return {
    request,
    get: (path) => call('GET', path),
    /** `headers` are extra request headers (the human-check token on a public submit). */
    post: (path, body, headers) => call('POST', path, body ?? {}, headers),
    put: (path, body) => call('PUT', path, body ?? {}),
    patch: (path, body) => call('PATCH', path, body ?? {}),
    delete: (path) => call('DELETE', path),
    /** Uploads a file: `fields` are the form fields, the file goes under `fileField`. */
    upload: (path, fileField, file, fields = {}) => {
      const form = new FormData()
      Object.entries(fields).forEach(([key, value]) => form.append(key, value))
      form.append(fileField, file, file.name ?? 'photo.jpg')
      return call('POST', path, form)
    },
    /** A file's bytes as a Blob. The browser may keep it (the server marks photos cacheable). */
    blob: async (path) => (await request('GET', path, { blob: true, cache: 'default' })).data,
  }
}
