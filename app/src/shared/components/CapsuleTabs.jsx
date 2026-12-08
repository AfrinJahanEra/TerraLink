import { useRef } from 'react'
import { cn } from '@/shared/utils/cn'
import { capsule, capsuleRow } from './capsule'

/**
 * Capsule tabs. Each tab shows the panel whose id is `${idPrefix}-${tab.id}`. Arrow keys, Home and End move
 * between tabs.
 */
export function CapsuleTabs({ tabs, value, onChange, label, idPrefix, size = 'md', className }) {
  const listRef = useRef(null)

  function onKeyDown(event) {
    const index = tabs.findIndex((tab) => tab.id === value)
    const target = { ArrowRight: index + 1, ArrowLeft: index - 1, Home: 0, End: tabs.length - 1 }[event.key]
    if (target === undefined) return
    event.preventDefault()
    const next = tabs[(target + tabs.length) % tabs.length]
    onChange(next.id)
    listRef.current?.querySelector(`#${idPrefix}-tab-${next.id}`)?.focus()
  }

  return (
    <div ref={listRef} role="tablist" aria-label={label} onKeyDown={onKeyDown} className={cn(capsuleRow, 'w-fit gap-1', className)}>
      {tabs.map((tab) => (
        <button
          key={tab.id}
          id={`${idPrefix}-tab-${tab.id}`}
          type="button"
          role="tab"
          aria-selected={tab.id === value}
          aria-controls={`${idPrefix}-${tab.id}`}
          tabIndex={tab.id === value ? 0 : -1}
          onClick={() => onChange(tab.id)}
          className={capsule(tab.id === value, size)}
        >
          {tab.label}
        </button>
      ))}
    </div>
  )
}

/** The same capsules as a switch between views of one thing. */
export function CapsuleSwitch({ options, value, onChange, label, size = 'md', className }) {
  return (
    <div role="group" aria-label={label} className={cn(capsuleRow, 'w-fit gap-1', className)}>
      {options.map((option) => (
        <button key={option.id} type="button" aria-pressed={option.id === value} onClick={() => onChange(option.id)} className={capsule(option.id === value, size)}>{option.label}</button>
      ))}
    </div>
  )
}
