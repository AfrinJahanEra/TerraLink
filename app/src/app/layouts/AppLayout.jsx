import { lazy, Suspense } from 'react'
import { Outlet, useLocation, useSearchParams } from 'react-router-dom'
import { canAccessPath, getPageTitle } from '@/domain/navigation'
import { useApp } from '@/store/useApp'
import { ChatWidget } from '@/features/assistant/ChatWidget'
import { MeetingProvider } from '@/features/meetings/MeetingProvider'
import { RestrictedPage } from './RestrictedPage'
import { Topbar } from './Topbar'

// Report & settings builds PDFs, so its code loads only when it is opened.
const SettingsSheet = lazy(() => import('@/features/settings/SettingsSheet').then((module) => ({ default: module.SettingsSheet })))

export function AppLayout() {
  const { pathname } = useLocation()
  const { role, can } = useApp()
  const [params, setParams] = useSearchParams()
  // `?sheet=report` or `?sheet=settings` on any workspace page opens Report & settings over it.
  const sheet = params.get('sheet')
  const setSheet = (tab) => setParams((current) => {
    if (tab) current.set('sheet', tab)
    else current.delete('sheet')
    return current
  }, { replace: true })
  const closeSheet = () => setSheet(null)

  return (
    <MeetingProvider>
      <div className="min-h-screen bg-slate-50">
        <Topbar title={getPageTitle(pathname)} />
        {/* Room at the bottom for the Ask AI button and, on phones, the tab bar under it. */}
        <main className="mx-auto w-full max-w-[1500px] p-4 pb-36 sm:p-5 sm:pb-36 md:pb-24 lg:p-6 lg:pb-24">
          {canAccessPath(role.id, pathname) ? <Outlet /> : <RestrictedPage role={role} pathname={pathname} />}
        </main>
        {can('assistant.use') && <ChatWidget />}
        {sheet !== null && <Suspense fallback={null}><SettingsSheet tab={sheet} onTab={setSheet} onClose={closeSheet} /></Suspense>}
      </div>
    </MeetingProvider>
  )
}
