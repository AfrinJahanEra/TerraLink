import { useCallback, useEffect, useRef } from 'react'

const FOCUSABLE = 'a[href], button:not([disabled]), input:not([disabled]):not([type="hidden"]), select:not([disabled]), textarea:not([disabled]), [tabindex]:not([tabindex="-1"])'

/** The dialogs that are open, innermost last: only the innermost answers Escape and Tab, so one Esc closes one dialog. */
const open = []

/**
 * Where Tab should go inside a dialog, or null to let the browser move on as usual. Tab on the last control returns to the first,
 * Shift+Tab on the first goes to the last, and a focus that has somehow left the dialog is brought back into it.
 * Pure, so it is tested without a browser.
 */
export function trapTarget({ items, active, shift, inside }) {
  if (!items.length) return 'dialog'
  const first = items[0]
  const last = items[items.length - 1]
  if (!inside) return shift ? last : first
  if (shift && active === first) return last
  if (!shift && active === last) return first
  return null
}

/**
 * Makes a dialog behave like one for people who use a keyboard or a screen reader: focus moves into it when it opens, Tab stays
 * inside it, Escape closes the innermost one, and focus goes back to what was focused before when it closes.
 *
 * Use it as the ref of the dialog's outer element: `const dialogRef = useDialogFocus(onClose)` then `<div ref={dialogRef} role="dialog" ...>`.
 * A control inside that already took focus (autoFocus) keeps it.
 */
export function useDialogFocus(onClose) {
  const close = useRef(onClose)
  useEffect(() => { close.current = onClose })

  return useCallback((element) => {
    if (!element) return undefined
    const before = document.activeElement
    open.push(element)
    const controls = () => [...element.querySelectorAll(FOCUSABLE)].filter((control) => control.getClientRects().length > 0 && control.tabIndex >= 0)
    if (!element.contains(document.activeElement)) {
      element.tabIndex = -1
      ;(controls()[0] ?? element).focus()
    }

    const onKeyDown = (event) => {
      if (open[open.length - 1] !== element) return
      if (event.key === 'Escape') {
        close.current?.()
        return
      }
      if (event.key !== 'Tab') return
      const target = trapTarget({ items: controls(), active: document.activeElement, shift: event.shiftKey, inside: element.contains(document.activeElement) })
      if (!target) return
      event.preventDefault()
      ;(target === 'dialog' ? element : target).focus()
    }
    window.addEventListener('keydown', onKeyDown)

    return () => {
      window.removeEventListener('keydown', onKeyDown)
      const index = open.indexOf(element)
      if (index >= 0) open.splice(index, 1)
      if (before?.isConnected && typeof before.focus === 'function') before.focus()
    }
  }, [])
}
