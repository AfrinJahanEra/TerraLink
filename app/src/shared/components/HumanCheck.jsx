import { useEffect, useRef, useState } from 'react'
import { humanCheck, loadTurnstile } from '@/shared/services/humanCheck'

/** The "not a robot" box, shown only when the site has a Turnstile key. Put it just above the button that sends the form. */
export function HumanCheck({ className = '' }) {
  const box = useRef(null)
  const [failed, setFailed] = useState(false)

  useEffect(() => {
    if (!humanCheck.enabled || !box.current) return undefined
    let widget = null
    let gone = false
    loadTurnstile().then((turnstile) => {
      if (gone || !box.current) return
      widget = turnstile.render(box.current, {
        sitekey: humanCheck.siteKey,
        callback: (value) => humanCheck.set(value),
        'expired-callback': () => humanCheck.set(''),
        'error-callback': () => humanCheck.set(''),
      })
    }).catch(() => { if (!gone) setFailed(true) })
    const unregister = humanCheck.register(() => { if (widget !== null) window.turnstile?.reset(widget) })
    return () => {
      gone = true
      unregister()
      humanCheck.set('')
      if (widget !== null) window.turnstile?.remove(widget)
    }
  }, [])

  if (!humanCheck.enabled) return null
  return (
    <div className={className}>
      <div ref={box} />
      {failed && <p role="alert" className="mt-1 text-xs text-rose-600">The robot check could not load. Check your connection and reload the page.</p>}
    </div>
  )
}
