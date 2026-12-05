import { useState } from 'react'
import { Outlet, useLocation } from 'react-router-dom'
import { canAccessPath, getPageTitle } from '../../constants/navigation'
import { useApp } from '../../hooks/useApp'
import { cn } from '../../utils/cn'
import { MobileTabBar } from './MobileTabBar'
import { MeetingProvider } from '../meetings/MeetingProvider'
import { RestrictedPage } from './RestrictedPage'
import { Sidebar } from './Sidebar'
import { Topbar } from './Topbar'

export function AppLayout() {
  const [collapsed, setCollapsed] = useState(false)
  const [mobileOpen, setMobileOpen] = useState(false)
  const { pathname } = useLocation()
  const { role } = useApp()

  return (
    <MeetingProvider>
    <div className="min-h-screen bg-slate-50">
      <Sidebar
        collapsed={collapsed}
        mobileOpen={mobileOpen}
        onCollapse={() => setCollapsed((value) => !value)}
        onClose={() => setMobileOpen(false)}
      />
      <div className={cn('min-h-screen transition-[margin] duration-200', collapsed ? 'lg:ml-[72px]' : 'lg:ml-[232px]')}>
        <Topbar title={getPageTitle(pathname)} onOpenMenu={() => setMobileOpen(true)} />
        <main className="mx-auto w-full max-w-[1500px] p-4 pb-24 sm:p-5 sm:pb-24 lg:p-6 lg:pb-6">
          {canAccessPath(role.id, pathname) ? <Outlet /> : <RestrictedPage role={role} pathname={pathname} />}
        </main>
      </div>
      <MobileTabBar onOpenMenu={() => setMobileOpen(true)} />
    </div>
    </MeetingProvider>
  )
}
