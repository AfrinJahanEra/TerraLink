import { Outlet, useLocation } from 'react-router-dom'
import { canAccessPath, getPageTitle } from '../../constants/navigation'
import { useApp } from '../../hooks/useApp'
import { ChatWidget } from '../assistant/ChatWidget'
import { MeetingProvider } from '../meetings/MeetingProvider'
import { RestrictedPage } from './RestrictedPage'
import { Topbar } from './Topbar'

export function AppLayout() {
  const { pathname } = useLocation()
  const { role, can } = useApp()

  return (
    <MeetingProvider>
      <div className="min-h-screen bg-slate-50">
        <Topbar title={getPageTitle(pathname)} />
        <main className="mx-auto w-full max-w-[1500px] p-4 pb-24 sm:p-5 sm:pb-24 lg:p-6 lg:pb-24">
          {canAccessPath(role.id, pathname) ? <Outlet /> : <RestrictedPage role={role} pathname={pathname} />}
        </main>
        {can('assistant.use') && <ChatWidget />}
      </div>
    </MeetingProvider>
  )
}
