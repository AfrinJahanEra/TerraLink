import { ChevronDown, LogOut, Settings } from 'lucide-react'
import { useRef, useState } from 'react'
import { Link, useLocation, useNavigate } from 'react-router-dom'
import { activeTabFor, getNavigationForRole } from '@/domain/navigation'
import { homePathFor } from '@/domain/roles'
import { useApp } from '@/store/useApp'
import { useClickOutside } from '@/shared/hooks/useClickOutside'
import { cn } from '@/shared/utils/cn'
import { Logo } from '@/shared/components/Logo'
import { capsule, capsuleRow } from '@/shared/components/capsule'
import { MobileTabBar } from './MobileTabBar'
import { NotificationBell } from '@/features/notifications/NotificationBell'

/** Round initials with a soft gradient and an "online" dot. */
function Avatar({ name, large = false }) {
  const initials = name.split(' ').map((part) => part[0]).slice(0, 2).join('')
  return (
    <span className="relative inline-flex shrink-0">
      <span className={cn('grid place-items-center rounded-full bg-gradient-to-br from-brand-500 to-brand-800 font-semibold text-white shadow-sm ring-2 ring-white', large ? 'size-11 text-sm' : 'size-9 text-xs')}>{initials}</span>
      <span aria-hidden="true" className={cn('absolute bottom-0 right-0 rounded-full bg-emerald-500 ring-2 ring-white', large ? 'size-3' : 'size-2.5')} />
    </span>
  )
}

function MenuItem({ icon: Icon, children, ...props }) {
  const Tag = props.to ? Link : 'button'
  return (
    <Tag {...props} {...(Tag === 'button' ? { type: 'button' } : {})} className="flex w-full items-center gap-2.5 rounded-lg px-3 py-2 text-left text-[13px] font-medium text-slate-700 transition hover:bg-slate-50 hover:text-slate-900">
      <Icon size={16} className="text-slate-400" />{children}
    </Tag>
  )
}

/**
 * The workspace header: the logo, one tab per job in the middle, and the notification bell and account menu.
 * On tablets the tabs get a second row; on phones they move to a bar along the bottom of the screen.
 */
export function Topbar({ title }) {
  const { role, signOut, can } = useApp()
  const navigate = useNavigate()
  const { pathname, search } = useLocation()
  // Report & settings opens over the current page, keeping its own query.
  const sheetParams = new URLSearchParams(search)
  sheetParams.set('sheet', can('reports.view') ? 'report' : 'settings')
  const [menuOpen, setMenuOpen] = useState(false)
  const menuRef = useRef(null)
  useClickOutside(menuRef, () => setMenuOpen(false), menuOpen)

  const tabs = getNavigationForRole(role.id)
  const activeTab = activeTabFor(tabs, pathname)
  const items = tabs.map((tab) => ({ tab, active: tab === activeTab }))

  function handleSignOut() {
    signOut()
    navigate('/login')
  }

  return (
    <>
    <header className="sticky top-0 z-30 border-b border-slate-200 bg-white/95 backdrop-blur">
      <h1 className="sr-only">{title}</h1>
      {/* Three columns on wide screens, so the tabs sit exactly in the middle; on tablets the tabs get their own row. */}
      <div className="mx-auto grid max-w-[1500px] grid-cols-[1fr_auto] items-center gap-x-4 px-4 sm:px-5 lg:grid-cols-[1fr_auto_1fr] lg:px-6">
        <Link to={homePathFor(role.id)} aria-label="TerraLink home" className="col-[1] row-[1] flex h-16 items-center justify-self-start"><Logo className="h-10" /></Link>

        <nav aria-label="Primary navigation" className="col-[1/-1] row-[2] hidden min-w-0 pb-3 md:block lg:col-[2] lg:row-[1] lg:pb-0">
          <div className={cn(capsuleRow, 'mx-auto w-fit gap-2 lg:gap-3')}>
            {items.map(({ tab, active }) => (
              <Link key={tab.path} to={tab.path} aria-current={active ? 'page' : undefined} className={capsule(active, 'nav')}>{tab.label}</Link>
            ))}
          </div>
        </nav>

        {/* What is waiting comes from the bell, beside the account menu. */}
        <div className="col-[2] row-[1] flex items-center gap-1 justify-self-end sm:gap-2 lg:col-[3]">
        <NotificationBell />
        <div className="relative" ref={menuRef}>
          <button type="button" onClick={() => setMenuOpen((open) => !open)} aria-expanded={menuOpen} aria-label="Account menu" className="flex items-center gap-2.5 rounded-full py-1 pl-1 pr-1 transition hover:bg-slate-100 sm:pr-3">
            <Avatar name={role.user.name} />
            <span className="hidden text-left sm:block">
              <span className="block max-w-32 truncate text-[13px] font-semibold leading-4 text-slate-900">{role.user.name}</span>
              <span className="block text-[11px] leading-4 text-slate-500">{role.label}</span>
            </span>
            <ChevronDown size={15} className={cn('hidden text-slate-400 transition sm:block', menuOpen && 'rotate-180')} />
          </button>

          {menuOpen && (
            <div className="absolute right-0 top-14 z-40 w-72 animate-fade-in rounded-2xl border border-slate-200 bg-white p-2 shadow-pop">
              <div className="flex items-center gap-3 rounded-xl bg-slate-50 px-3 py-3">
                <Avatar name={role.user.name} large />
                <div className="min-w-0">
                  <p className="truncate text-sm font-semibold text-slate-900">{role.user.name}</p>
                  <p className="truncate text-xs text-slate-500">{role.user.email}</p>
                  <p className="mt-1 text-[11px] font-medium text-slate-600">{role.label}</p>
                </div>
              </div>

              <div className="mt-2 space-y-0.5">
                <MenuItem icon={Settings} to={`${pathname}?${sheetParams}`} onClick={() => setMenuOpen(false)}>{can('reports.view') ? 'Report & settings' : 'Settings'}</MenuItem>
                <MenuItem icon={LogOut} onClick={handleSignOut}>Sign out</MenuItem>
              </div>
            </div>
          )}
        </div>
        </div>
      </div>
    </header>
    {/* Outside the header: its backdrop blur would otherwise trap these fixed elements inside the bar. */}
    <MobileTabBar items={items} />
    </>
  )
}
