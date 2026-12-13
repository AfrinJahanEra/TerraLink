import { LogOut } from 'lucide-react'
import { Link, Navigate, Outlet, useLocation, useNavigate } from 'react-router-dom'
import { MobileTabBar } from '@/app/layouts/MobileTabBar'
import { Logo } from '@/shared/components/Logo'
import { PageSkeleton } from '@/shared/components/PageSkeleton'
import { apiMode } from '@/shared/services/api'
import { cn } from '@/shared/utils/cn'
import { useApp } from '@/store/useApp'

const TABS = [
  { path: '/volunteer', label: 'My details', short: 'Details', exact: true },
  { path: '/volunteer/assignments', label: 'Assignments', short: 'Work' },
  { path: '/volunteer/certificates', label: 'Certificates', short: 'Certificates' },
  { path: '/atlas', label: 'Water atlas', short: 'Atlas' },
]

/**
 * The volunteer's own pages: a bar with their tabs, and nothing of the staff workspace. Anyone who is not a signed-in
 * volunteer is sent to the Volunteer Login. The same shell also holds the water atlas for a volunteer.
 */
export function VolunteerLayout() {
  const { auth, role, signOut } = useApp()
  const { pathname } = useLocation()
  const navigate = useNavigate()
  if (!apiMode) return <Navigate to="/volunteer/login" replace />
  if (auth.status === 'loading') return <PageSkeleton />
  if (!role?.volunteer) return <Navigate to="/volunteer/login" replace />

  const tabs = TABS.map((tab) => ({ tab, active: tab.exact ? pathname === tab.path : pathname.startsWith(tab.path) }))
  async function leave() {
    await signOut()
    navigate('/volunteer/login')
  }

  return (
    <div className="flex min-h-screen flex-col bg-slate-100 pb-[calc(4rem+env(safe-area-inset-bottom))] md:pb-0">
      <header className="sticky top-0 z-[900] border-b border-brand-800 bg-brand-700 text-white shadow-[0_1px_0_rgba(0,0,0,0.12)]">
        <div className="mx-auto grid h-14 max-w-[1100px] grid-cols-[auto_minmax(0,1fr)_auto] items-center gap-2 px-3 sm:gap-3 sm:px-5">
          <Link to="/volunteer" aria-label="TerraLink volunteers" className="flex shrink-0 items-center"><Logo inverse className="h-8" /></Link>
          <nav aria-label="Main" className="hidden justify-center gap-3 md:flex">
            {tabs.map(({ tab, active }) => (
              <Link key={tab.path} to={tab.path} aria-current={active ? 'page' : undefined} className={cn('inline-flex h-9 items-center whitespace-nowrap rounded-lg px-4 text-[13.5px] font-semibold transition focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-white/60', active ? 'bg-white/15 text-white' : 'text-white/70 hover:bg-white/10 hover:text-white')}>{tab.label}</Link>
            ))}
          </nav>
          <div className="col-start-3 flex items-center gap-2">
            <span className="hidden max-w-36 truncate text-[13px] font-semibold text-white/90 sm:block">{role.user.name}</span>
            <button type="button" onClick={leave} className="inline-flex h-9 items-center gap-1.5 whitespace-nowrap rounded-lg border border-white/20 px-3 text-[13px] font-semibold text-white transition hover:bg-white/10"><LogOut size={14} />Sign out</button>
          </div>
        </div>
      </header>

      <main className="mx-auto flex w-full max-w-[1100px] flex-1 flex-col px-3 py-4 sm:px-5 sm:py-6"><Outlet /></main>
      <MobileTabBar items={tabs.map(({ tab, active }) => ({ tab: { ...tab, label: tab.short }, active }))} />
    </div>
  )
}
