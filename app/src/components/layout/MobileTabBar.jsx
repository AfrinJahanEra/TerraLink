import { Menu } from 'lucide-react'
import { NavLink, useLocation } from 'react-router-dom'
import { getNavigationForRole, isNavItemActive } from '../../constants/navigation'
import { useApp } from '../../hooks/useApp'
import { cn } from '../../utils/cn'

const SLOTS = 4

/** Phone navigation: the first four pages for the role stay one thumb-tap away; Menu opens the rest. */
export function MobileTabBar({ onOpenMenu }) {
  const { role } = useApp()
  const { pathname } = useLocation()
  const items = getNavigationForRole(role.id).flatMap((group) => group.items).slice(0, SLOTS)

  return (
    <nav aria-label="Main" className="fixed inset-x-0 bottom-0 z-40 grid border-t border-slate-200 bg-slate-50 pb-[env(safe-area-inset-bottom)] lg:hidden" style={{ gridTemplateColumns: `repeat(${items.length + 1}, minmax(0, 1fr))` }}>
      {items.map((item) => {
        const Icon = item.icon
        const active = isNavItemActive(item, pathname)
        return (
          <NavLink key={item.path} to={item.path} end aria-current={active ? 'page' : undefined} className={cn('flex min-h-14 flex-col items-center justify-center gap-0.5 text-[12px] font-semibold', active ? 'text-brand-700' : 'text-slate-600')}>
            <Icon size={19} strokeWidth={active ? 2.2 : 1.8} aria-hidden="true" />
            <span className="max-w-full truncate px-1">{item.label}</span>
          </NavLink>
        )
      })}
      <button type="button" onClick={onOpenMenu} className="flex min-h-14 flex-col items-center justify-center gap-0.5 text-[12px] font-semibold text-slate-600">
        <Menu size={19} aria-hidden="true" />Menu
      </button>
    </nav>
  )
}
