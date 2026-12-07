import { ChevronDown, FileText, LogOut, RotateCcw, ShieldCheck } from 'lucide-react'
import { useRef, useState } from 'react'
import { Link, useLocation, useNavigate } from 'react-router-dom'
import { activeTabFor, getNavigationForRole } from '../../constants/navigation'
import { homePathFor } from '../../constants/roles'
import { useApp } from '../../hooks/useApp'
import { useClickOutside } from '../../hooks/useClickOutside'
import { cn } from '../../utils/cn'
import { navBadges } from '../../utils/navBadges'
import { Logo } from '../brand/Logo'
import { capsule, capsuleRow } from '../ui/capsule'
import { AccessPanel } from './AccessPanel'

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

/** The workspace header: the logo, one capsule tab per job in the middle, and the account menu. On phones the tabs get a second row. */
export function Topbar({ title }) {
  const { role, signOut, can, resetDemo, scope } = useApp()
  const navigate = useNavigate()
  const { pathname } = useLocation()
  const [menuOpen, setMenuOpen] = useState(false)
  const [confirmReset, setConfirmReset] = useState(false)
  const [accessOpen, setAccessOpen] = useState(false)
  const menuRef = useRef(null)
  useClickOutside(menuRef, () => { setMenuOpen(false); setConfirmReset(false) }, menuOpen)

  const tabs = getNavigationForRole(role.id)
  const activeTab = activeTabFor(tabs, pathname)
  const counts = navBadges(role.id, scope)
  const closeMenu = () => { setMenuOpen(false); setConfirmReset(false) }

  function handleSignOut() {
    signOut()
    navigate('/login')
  }

  function handleReset() {
    resetDemo()
    closeMenu()
    navigate(homePathFor(role.id))
  }

  return (
    <>
    <header className="sticky top-0 z-30 border-b border-slate-200 bg-white/95 backdrop-blur">
      <h1 className="sr-only">{title}</h1>
      {/* Three columns on wide screens, so the tabs sit exactly in the middle; on phones the tabs get their own row. */}
      <div className="mx-auto grid max-w-[1500px] grid-cols-[1fr_auto] items-center gap-x-4 px-4 sm:px-5 lg:grid-cols-[1fr_auto_1fr] lg:px-6">
        <Link to={homePathFor(role.id)} aria-label="TerraLink home" className="col-[1] row-[1] flex h-16 items-center justify-self-start"><Logo /></Link>

        <nav aria-label="Primary navigation" className="col-[1/-1] row-[2] -mx-2 min-w-0 pb-3 sm:mx-0 lg:col-[2] lg:row-[1] lg:pb-0">
          <div className={cn(capsuleRow, 'mx-auto w-fit gap-0.5 sm:gap-1')}>
            {tabs.map((tab) => {
              const active = tab === activeTab
              const count = tab.badge ? counts[tab.badge] ?? 0 : 0
              return (
                <Link key={tab.path} to={tab.path} aria-current={active ? 'page' : undefined} className={capsule(active, 'nav')}>
                  {tab.label}
                  {count > 0 && <span className={cn('tabular-nums', active ? 'text-slate-500' : 'text-slate-400')}><span className="sr-only">, waiting: </span>{count}</span>}
                </Link>
              )
            })}
          </div>
        </nav>

        <div className="relative col-[2] row-[1] justify-self-end lg:col-[3]" ref={menuRef}>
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
                {can('reports.view') && <MenuItem icon={FileText} to="/reports" onClick={closeMenu}>Progress reports</MenuItem>}
                <MenuItem icon={ShieldCheck} onClick={() => { closeMenu(); setAccessOpen(true) }}>My role and access</MenuItem>
                {can('workspace.reset') && !confirmReset && <MenuItem icon={RotateCcw} onClick={() => setConfirmReset(true)}>Reset sample data</MenuItem>}
              </div>

              {confirmReset && (
                <div className="mx-1 my-1 rounded-lg bg-slate-50 px-3 py-2.5">
                  <p className="text-xs leading-5 text-slate-600">Restore the original sample data? Everything added since, by any user, will be removed.</p>
                  <div className="mt-2 flex gap-2">
                    <button type="button" onClick={handleReset} className="h-8 rounded-lg bg-rose-600 px-3 text-xs font-semibold text-white hover:bg-rose-700">Reset</button>
                    <button type="button" onClick={() => setConfirmReset(false)} className="h-8 rounded-lg px-3 text-xs font-semibold text-slate-600 hover:bg-slate-100">Cancel</button>
                  </div>
                </div>
              )}

              <div className="my-2 border-t border-slate-100" />
              <MenuItem icon={LogOut} onClick={handleSignOut}>Sign out</MenuItem>
            </div>
          )}
        </div>
      </div>
    </header>
    {/* Outside the header: its backdrop blur would otherwise trap this fixed panel inside the bar. */}
    <AccessPanel open={accessOpen} role={role} onClose={() => setAccessOpen(false)} />
    </>
  )
}
