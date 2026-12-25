import { Link, Outlet, useLocation } from 'react-router-dom'
import { cn } from '@/shared/utils/cn'
import { LanguageToggle } from '@/shared/components/LanguageToggle'
import { Logo } from '@/shared/components/Logo'
import { useT } from '@/shared/i18n/useT'
import { MobileTabBar } from './MobileTabBar'

const TABS = [
  { path: '/report', label: 'Report a problem', short: 'Report' },
  { path: '/explore', label: 'Explore', short: 'Explore' },
  { path: '/atlas', label: 'Water atlas', short: 'Atlas' },
]

/**
 * Shell for residents, who need no account: report a problem, explore every report, the water atlas, and Staff log in.
 * As on the staff side, the tabs sit in the top bar on wide screens and along the bottom on phones.
 */
export function PublicLayout() {
  const { pathname } = useLocation()
  const { t } = useT()
  const tabs = TABS.map((tab) => ({ tab: { ...tab, label: t(tab.label), short: t(tab.short) }, active: pathname.startsWith(tab.path) }))

  return (
    <div className="flex min-h-screen flex-col bg-slate-100 pb-[calc(4rem+env(safe-area-inset-bottom))] md:pb-0">
      <header className="sticky top-0 z-[900] border-b border-brand-800 bg-brand-700 text-white shadow-[0_1px_0_rgba(0,0,0,0.12)]">
        <div className="mx-auto grid h-14 max-w-[1480px] grid-cols-[auto_minmax(0,1fr)_auto] items-center gap-2 px-3 sm:gap-3 sm:px-5">
          <Link to="/" aria-label="TerraLink home" className="flex shrink-0 items-center"><Logo inverse className="h-8" /></Link>
          <nav aria-label="Main" className="hidden justify-center gap-3 md:flex">
            {tabs.map(({ tab, active }) => (
              <Link
                key={tab.path}
                to={tab.path}
                aria-current={active ? 'page' : undefined}
                className={cn(
                  'inline-flex h-9 items-center whitespace-nowrap rounded-lg px-4 text-[13.5px] font-semibold transition focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-white/60',
                  active ? 'bg-white/15 text-white' : 'text-white/70 hover:bg-white/10 hover:text-white',
                )}
              >
                {tab.label}
              </Link>
            ))}
          </nav>
          <div className="col-start-3 flex items-center gap-2">
            <LanguageToggle />
            <Link to="/volunteer/login" className="inline-flex h-9 items-center whitespace-nowrap rounded-lg px-2 text-[13px] font-semibold text-white/80 transition hover:bg-white/10 hover:text-white sm:px-3"><span className="sm:hidden">{t('Volunteer')}</span><span className="hidden sm:inline">{t('Volunteer login')}</span></Link>
            <Link to="/login" className="inline-flex h-9 items-center whitespace-nowrap rounded-lg border border-white/20 px-3 text-[13px] font-semibold text-white transition hover:bg-white/10">{t('Staff log in')}</Link>
          </div>
        </div>
      </header>

      <main className="mx-auto flex w-full max-w-[1480px] flex-1 flex-col px-3 py-4 sm:px-5 sm:py-5">
        <Outlet />
      </main>

      <footer className="border-t border-slate-200 bg-white">
        <p className="mx-auto max-w-[1480px] px-3 py-3 text-[11px] leading-5 text-slate-500 sm:px-5">
          Lake outlines © OpenStreetMap contributors · Satellite images © Esri · Contains modified Copernicus Sentinel data
        </p>
      </footer>

      <MobileTabBar items={tabs.map(({ tab, active }) => ({ tab: { ...tab, label: tab.short }, active }))} />
    </div>
  )
}
