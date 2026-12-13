import { useCallback, useEffect, useRef, useState } from 'react'

/**
 * Loads something from the API and lets the page load it again after a change. `load` is called again whenever `key`
 * changes. Resolves to { data, error, loading, reload, setData }; `error` is the ApiError's message in plain words.
 */
export function useLoad(load, key = '') {
  const [state, setState] = useState({ data: null, error: '', loading: true })
  const latest = useRef(load)
  useEffect(() => { latest.current = load })

  const reload = useCallback(async () => {
    try {
      const data = await latest.current()
      setState({ data, error: '', loading: false })
      return data
    } catch (error) {
      setState((current) => ({ ...current, error: error instanceof Error ? error.message : 'Something went wrong. Try again.', loading: false }))
      return null
    }
  }, [])

  useEffect(() => {
    let live = true
    setState((current) => ({ ...current, loading: true }))
    latest.current().then(
      (data) => { if (live) setState({ data, error: '', loading: false }) },
      (error) => { if (live) setState({ data: null, error: error instanceof Error ? error.message : 'Something went wrong. Try again.', loading: false }) },
    )
    return () => { live = false }
  }, [key])

  const setData = useCallback((data) => setState((current) => ({ ...current, data })), [])
  return { ...state, reload, setData }
}

/** Runs a change and reports it: `busy` while it runs, `error` in words if it failed. Resolves to the result or null. */
export function useAction() {
  const [state, setState] = useState({ busy: false, error: null })
  const run = useCallback(async (action) => {
    setState({ busy: true, error: null })
    try {
      const result = await action()
      setState({ busy: false, error: null })
      return result ?? true
    } catch (error) {
      setState({ busy: false, error })
      return null
    }
  }, [])
  return { ...state, run, clear: () => setState({ busy: false, error: null }) }
}
