import { useCallback, useEffect, useState } from 'react'
import { CHECK_TIMEOUT_MS, checkState, serviceChecks } from './docsModel'

/** One check, timed. Never throws: a failure is a result. */
async function runCheck(check) {
  if (check.kind === 'off') return { ...check, state: 'off', ms: null }
  const started = performance.now()
  let ok
  try {
    if (check.kind === 'image') {
      ok = await new Promise((resolve) => {
        const image = new Image()
        const timer = window.setTimeout(() => { image.src = ''; resolve(false) }, CHECK_TIMEOUT_MS)
        image.onload = () => { window.clearTimeout(timer); resolve(true) }
        image.onerror = () => { window.clearTimeout(timer); resolve(false) }
        image.src = `${check.url}?check=${Date.now()}`
      })
    } else {
      const controller = new AbortController()
      const timer = window.setTimeout(() => controller.abort(), CHECK_TIMEOUT_MS)
      const response = await fetch(check.url, { method: check.method ?? 'GET', cache: 'no-store', signal: controller.signal, credentials: 'omit' })
      window.clearTimeout(timer)
      ok = response.ok
    }
  } catch {
    ok = false
  }
  const ms = Math.round(performance.now() - started)
  return { ...check, ms, state: checkState({ ok, ms }) }
}

/**
 * Checks, from this browser, the services the page and the demo rely on, once when the page opens and again on request.
 * Nothing is sent anywhere but to the service being checked, and no result is stored.
 */
export function useServiceStatus({ apiUrl, base = import.meta.env.BASE_URL } = {}) {
  const [results, setResults] = useState(() => Object.fromEntries(serviceChecks({ apiUrl, base }).map((check) => [check.id, { ...check, state: check.kind === 'off' ? 'off' : 'checking', ms: null }])))
  const [checkedAt, setCheckedAt] = useState(null)
  const [round, setRound] = useState(0)

  useEffect(() => {
    let live = true
    const checks = serviceChecks({ apiUrl, base })
    Promise.all(checks.map(async (check) => {
      const result = await runCheck(check)
      if (live) setResults((current) => ({ ...current, [check.id]: result }))
    })).then(() => { if (live) setCheckedAt(new Date()) })
    return () => { live = false }
  }, [apiUrl, base, round])

  const recheck = useCallback(() => {
    setResults((current) => Object.fromEntries(Object.entries(current).map(([id, result]) => [id, { ...result, state: result.state === 'off' ? 'off' : 'checking', ms: null }])))
    setRound((value) => value + 1)
  }, [])
  return { results, checkedAt, recheck }
}
