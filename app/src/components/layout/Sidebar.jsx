import { ChevronDown, PanelLeftClose, PanelLeftOpen, X } from 'lucide-react'
import { NavLink, useLocation } from 'react-router-dom'
import { getNavigationForRole, isNavItemActive } from '../../constants/navigation'
import { useApp } from '../../hooks/useApp'
import { cn } from '../../utils/cn'
import { Logo } from '../brand/Logo'

export function Sidebar({ collapsed, mobileOpen, onCollapse, onClose }) {
  const { role } = useApp()
  const { pathname } = useLocation()
  const navigation = getNavigationForRole(role.id)

  return (
    <>
      {mobileOpen && (
        <button
          type="button"
          aria-label="Close navigation"
          onClick={onClose}
          className="fixed inset-0 z-40 bg-slate-950/40 lg:hidden"
        />
      )}

      <aside
        className={cn(
          'fixed inset-y-0 left-0 z-50 flex flex-col border-r border-slate-200 bg-slate-50 text-slate-900 transition-all duration-200 lg:translate-x-0',
          collapsed ? 'lg:w-[72px]' : 'lg:w-[232px]',
          mobileOpen ? 'w-[248px] translate-x-0 shadow-pop' : 'w-[248px] -translate-x-full',
        )}
      >
        <div className={cn('flex h-16 shrink-0 items-center border-b border-slate-200', collapsed ? 'lg:justify-center lg:px-0' : 'px-4')}>
          <Logo compact={collapsed} />
          <button
            type="button"
            aria-label="Close navigation"
            onClick={onClose}
            className="ml-auto grid size-8 place-items-center rounded-md text-slate-500 transition hover:bg-slate-100 hover:text-slate-900 lg:hidden"
          >
            <X size={16} />
          </button>
        </div>

        <nav className="sidebar-scroll min-h-0 flex-1 overflow-y-auto px-3 pb-3 pt-5" aria-label="Primary navigation">
          {navigation.map((group) => {
            const links = (
              <div className="sidebar-items">
                {group.items.map((item) => {
                  const { label, path, icon: Icon } = item
                  const isActive = isNavItemActive(item, pathname)
                  return (
                    <NavLink
                      key={path}
                      to={path}
                      end
                      onClick={onClose}
                      title={collapsed ? label : undefined}
                      aria-current={isActive ? 'page' : undefined}
                      className={cn(
                        'sidebar-link group relative flex items-center gap-3 px-3 text-[14px] transition-colors duration-150',
                        collapsed && 'lg:justify-center lg:px-0',
                        isActive
                          ? 'bg-brand-100 font-semibold text-brand-800'
                          : 'font-medium text-slate-700 hover:bg-slate-100 hover:text-slate-900',
                      )}
                    >
                      {isActive && <span aria-hidden="true" className="absolute inset-y-1.5 left-0 w-[3px] bg-brand-600" />}
                      <Icon size={15} strokeWidth={isActive ? 2.1 : 1.8} className={cn('shrink-0 transition-colors', isActive ? 'text-brand-700' : 'text-slate-500 group-hover:text-slate-800')} />
                      <span className={cn('min-w-0 flex-1 truncate', collapsed && 'lg:hidden')}>{label}</span>
                    </NavLink>
                  )
                })}
              </div>
            )

            // The utility group folds away so the main five stay in view; it opens by itself when you are inside it.
            if (group.collapsible && !collapsed) {
              const inside = group.items.some((item) => isNavItemActive(item, pathname))
              return (
                <details key={group.label} open={inside} className="sidebar-group group/more border-t border-slate-200 pt-3">
                  <summary className="flex h-9 cursor-pointer list-none items-center justify-between px-3 text-[13px] font-semibold text-slate-600 hover:text-slate-900 [&::-webkit-details-marker]:hidden">
                    {group.label}<ChevronDown size={14} className="transition group-open/more:rotate-180" />
                  </summary>
                  <div className="mt-1">{links}</div>
                </details>
              )
            }

            return (
              <div key={group.label} className="sidebar-group">
                {collapsed
                  ? <span aria-hidden="true" className="mx-auto mb-2 hidden h-px w-6 bg-slate-200 lg:block" />
                  : null}
                <p className="sr-only">{group.label}</p>
                {links}
              </div>
            )
          })}
        </nav>

        <div className="hidden shrink-0 border-t border-slate-200 p-3 lg:block">
          <button
            type="button"
            onClick={onCollapse}
            aria-label={collapsed ? 'Expand sidebar' : 'Collapse sidebar'}
            title={collapsed ? 'Expand sidebar' : undefined}
            className={cn('flex h-8 w-full items-center gap-3 rounded-md px-3 text-[12px] font-medium text-slate-500 transition hover:bg-slate-100 hover:text-slate-900', collapsed && 'justify-center px-0')}
          >
            {collapsed ? <PanelLeftOpen size={15} /> : <><PanelLeftClose size={15} /><span>Collapse</span></>}
          </button>
        </div>
      </aside>
    </>
  )
}
