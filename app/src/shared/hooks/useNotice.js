import { useCallback, useEffect, useRef, useState } from 'react'

// A failure stays this much longer than a success: it is the message people most need to read, and 3 seconds is not enough.
const ERROR_EXTRA_MS = 4000

/** A message that shows for a few seconds. `showNotice(text)` for news, `showNotice(text, 'error')` for a failure. */
export function useNotice(duration = 3000) {
  const [state, setState] = useState({ message: '', tone: 'info' })
  const timer = useRef(null)

  const showNotice = useCallback((message, tone = 'info') => {
    window.clearTimeout(timer.current)
    setState({ message, tone })
    timer.current = window.setTimeout(() => setState({ message: '', tone: 'info' }), tone === 'error' ? duration + ERROR_EXTRA_MS : duration)
  }, [duration])

  useEffect(() => () => window.clearTimeout(timer.current), [])

  return [state.message, showNotice, state.tone]
}
