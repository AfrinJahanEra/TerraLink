/**
 * The "I am not a robot" check (Cloudflare Turnstile) that the server asks for on public report, join and volunteer sign-up requests
 * when it has a secret for it. It is on only when VITE_TURNSTILE_SITE_KEY is set (the site key is public by design); without it
 * nothing is shown and nothing is sent, which is what the server expects while its TURNSTILE_SECRET is empty.
 *
 * A token works once, so each submit takes the current one and the widget is asked for a fresh one straight away.
 */
const siteKey = (import.meta.env.VITE_TURNSTILE_SITE_KEY ?? '').trim()

export const TURNSTILE_HEADER = 'cf-turnstile-response'

let token = ''
let reset = null

export const humanCheck = {
  siteKey,
  enabled: Boolean(siteKey),
  set(value) { token = value || '' },
  /** The widget on screen registers how to ask for a fresh token; returns what to call when it goes away. */
  register(fn) {
    reset = fn
    return () => { if (reset === fn) reset = null }
  },
  /** The header for one request: the token (used up, so the widget is reset), or none when the check is off. */
  headers() {
    if (!siteKey) return {}
    if (!token) throw new Error('Tick the box to show you are not a robot, then send again.')
    const value = token
    token = ''
    reset?.()
    return { [TURNSTILE_HEADER]: value }
  },
}

let script = null

/** Loads Cloudflare's script once and resolves with its `turnstile` object. */
export function loadTurnstile() {
  if (typeof window === 'undefined') return Promise.reject(new Error('No window.'))
  if (window.turnstile) return Promise.resolve(window.turnstile)
  script ??= new Promise((resolve, reject) => {
    const element = document.createElement('script')
    element.src = 'https://challenges.cloudflare.com/turnstile/v0/api.js?render=explicit'
    element.async = true
    element.onload = () => (window.turnstile ? resolve(window.turnstile) : reject(new Error('The human check did not start.')))
    element.onerror = () => { script = null; reject(new Error('The human check could not be loaded.')) }
    document.head.appendChild(element)
  })
  return script
}
