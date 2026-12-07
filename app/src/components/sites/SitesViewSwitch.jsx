import { Link, useLocation } from 'react-router-dom'
import { useApp } from '../../hooks/useApp'
import { cn } from '../../utils/cn'
import { capsule, capsuleRow } from '../ui/capsule'

const VIEWS = [['/map', 'Map'], ['/sites', 'List']]

/** The Sites tab has two views of the same lakes. Shown only to roles that can open the list. */
export function SitesViewSwitch() {
  const { can } = useApp()
  const { pathname } = useLocation()
  if (!can('sites.register')) return null

  return (
    <div role="group" aria-label="Sites view" className={cn(capsuleRow, 'w-fit gap-1')}>
      {VIEWS.map(([to, label]) => (
        <Link key={to} to={to} aria-current={pathname === to ? 'page' : undefined} className={capsule(pathname === to)}>{label}</Link>
      ))}
    </div>
  )
}
