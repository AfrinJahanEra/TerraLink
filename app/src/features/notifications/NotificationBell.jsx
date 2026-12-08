import { Bell } from 'lucide-react'
import { useEffect, useMemo, useRef, useState } from 'react'
import { Link } from 'react-router-dom'
import { useApp } from '@/store/useApp'
import { useClickOutside } from '@/shared/hooks/useClickOutside'
import { useLocalStorage } from '@/shared/hooks/useLocalStorage'
import { cn } from '@/shared/utils/cn'
import { notificationGroups } from '@/features/notifications/utils/notificationGroups'

const SHOWN = 3

/**
 * The bell in the top bar. Its number is what arrived since the list was last opened; the list shows everything still
 * waiting, grouped, with a dot on what is new. Each item opens the report, task, lake or request it is about.
 */
export function NotificationBell() {
  const { role, scope } = useApp()
  const [open, setOpen] = useState(false)
  const [fresh, setFresh] = useState(() => new Set())
  const [seen, setSeen] = useLocalStorage(`terralink.notifications.seen.${role.id}`, [])
  const ref = useRef(null)
  useClickOutside(ref, () => setOpen(false), open)

  const groups = useMemo(() => notificationGroups(role.id, scope), [role.id, scope])
  const ids = groups.flatMap((group) => group.items.map((item) => item.id))
  const unseen = ids.filter((id) => !seen.includes(id))

  useEffect(() => {
    if (!open) return undefined
    const onKeyDown = (event) => { if (event.key === 'Escape') setOpen(false) }
    window.addEventListener('keydown', onKeyDown)
    return () => window.removeEventListener('keydown', onKeyDown)
  }, [open])

  function toggle() {
    if (!open) {
      // Opening the list marks everything in it as seen; the dots keep showing what was new this time.
      setFresh(new Set(unseen))
      setSeen(ids)
    }
    setOpen((value) => !value)
  }

  const close = () => setOpen(false)

  return (
    <div ref={ref} className="relative">
      <button
        type="button"
        onClick={toggle}
        aria-expanded={open}
        aria-label={unseen.length ? `Notifications, ${unseen.length} new` : 'Notifications'}
        className={cn('relative grid size-10 place-items-center rounded-full text-slate-600 transition hover:bg-slate-100 hover:text-slate-900', open && 'bg-slate-100 text-slate-900')}
      >
        <Bell size={19} />
        {unseen.length > 0 && (
          <span aria-hidden="true" className="absolute right-1 top-1 min-w-[1.125rem] rounded-full bg-rose-600 px-1 text-center text-[10px] font-bold leading-[1.125rem] text-white ring-2 ring-white">
            {unseen.length > 9 ? '9+' : unseen.length}
          </span>
        )}
      </button>

      {open && (
        <div className="fixed inset-x-3 top-16 z-40 animate-fade-in overflow-hidden rounded-2xl border border-slate-200 bg-white shadow-pop sm:absolute sm:inset-x-auto sm:right-0 sm:top-12 sm:w-96">
          <p className="border-b border-slate-100 px-4 py-3 text-sm font-semibold text-slate-900">Notifications</p>
          {groups.length === 0 ? (
            <p className="px-4 py-12 text-center text-xs text-slate-500">You're all caught up.</p>
          ) : (
            <div className="thin-scroll max-h-[min(70vh,30rem)] divide-y divide-slate-100 overflow-y-auto">
              {groups.map((group) => (
                <section key={group.id} aria-label={group.label} className="p-2">
                  <h3 className="flex items-center justify-between px-2 pb-1 pt-1.5 text-[11px] font-semibold uppercase tracking-[0.08em] text-slate-400">
                    {group.label}<span className="tabular-nums">{group.items.length}</span>
                  </h3>
                  <ul>
                    {group.items.slice(0, SHOWN).map((item) => (
                      <li key={item.id}>
                        <Link to={item.to} onClick={close} className="block rounded-lg px-2 py-2 transition-colors hover:bg-slate-50">
                          <span className="flex items-center gap-2">
                            <span className="min-w-0 flex-1 truncate text-[13px] font-medium text-slate-900">{item.title}</span>
                            {fresh.has(item.id) && <span className="size-2 shrink-0 rounded-full bg-rose-500"><span className="sr-only">New</span></span>}
                          </span>
                          <span className="block truncate text-xs text-slate-500">{item.detail}</span>
                        </Link>
                      </li>
                    ))}
                  </ul>
                  {group.items.length > SHOWN && (
                    <Link to={group.to} onClick={close} className="block px-2 py-1.5 text-xs font-semibold text-slate-600 hover:text-slate-950">View all {group.items.length}</Link>
                  )}
                </section>
              ))}
            </div>
          )}
        </div>
      )}
    </div>
  )
}
