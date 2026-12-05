import {
  Camera,
  ChartNoAxesCombined,
  ClipboardCheck,
  Sparkles,
  FileText,
  Layers,
  LayoutDashboard,
  MapPinned,
  Satellite,
  TableProperties,
  Users,
} from 'lucide-react'
import { can } from './access'

/** Each item is shown to a role only when it holds the item's permission. */
export const NAV_ITEMS = [
  { label: 'Work', items: [
    { label: 'Today', path: '/dashboard', icon: LayoutDashboard, permission: 'dashboard.view' },
    { label: 'Tasks', path: '/tasks', icon: ClipboardCheck, permission: 'tasks.view' },
    { label: 'Community reports', path: '/community', icon: Camera, permission: 'community.view' },
  ] },
  { label: 'Water', items: [
    { label: 'Map', path: '/map', icon: MapPinned, permission: 'map.view' },
    { label: 'Water bodies', path: '/sites', icon: TableProperties, permission: 'sites.register', alsoActiveOn: ['/sites/', '/compare/'] },
    // Reached from a water body, so they stay route-guarded but out of the rail: a rail entry
    // pinned to one lake made "all sites" and "one site" look like the same thing.
    { label: 'Site review', path: '/sites/gulshan-baridhara-lake', matchPrefix: '/sites/', icon: Satellite, permission: 'sites.review', hidden: true },
    { label: 'Satellite comparison', path: '/compare/hatirjheel', matchPrefix: '/compare/', icon: Layers, permission: 'measurement.run', hidden: true },
  ] },
  { label: 'Admin', items: [
    { label: 'Budgets', path: '/budget', icon: ChartNoAxesCombined, permission: 'budget.view' },
    { label: 'Team', path: '/team', icon: Users, permission: 'team.view' },
    { label: 'Reports', path: '/reports', icon: FileText, permission: 'reports.view' },
    { label: 'Copilot', path: '/assistant', icon: Sparkles, permission: 'assistant.use' },
  ] },
]

export const FLAT_NAV_ITEMS = NAV_ITEMS.flatMap((group) => group.items)

function itemForPath(path) {
  return FLAT_NAV_ITEMS.find((entry) => entry.path === path || (entry.matchPrefix && path.startsWith(entry.matchPrefix)))
}

/** The page behind a path, or undefined for paths that are not workspace pages (redirects, unknown). */
export function pageForPath(path) {
  return itemForPath(path)
}

export function canAccessPath(roleId, path) {
  const item = itemForPath(path)
  if (!item) return true
  // A coordinator may open the read-only record of a site they have a task at, reached from the task.
  if (item.matchPrefix === '/sites/' && can(roleId, 'sites.assigned')) return true
  return can(roleId, item.permission)
}

export function getNavigationForRole(roleId) {
  return NAV_ITEMS.map((group) => ({
    ...group,
    items: group.items.filter((item) => !item.hidden && can(roleId, item.permission)),
  })).filter((group) => group.items.length)
}

export function isNavItemActive(item, pathname) {
  if (item.alsoActiveOn?.some((prefix) => pathname.startsWith(prefix))) return true
  return item.matchPrefix ? pathname.startsWith(item.matchPrefix) : pathname === item.path
}

export function getPageTitle(pathname) {
  const exact = FLAT_NAV_ITEMS.find((item) => item.path === pathname && !item.matchPrefix)
  if (exact) return exact.label
  if (pathname.startsWith('/sites/')) return 'Site review'
  if (pathname.startsWith('/compare/')) return 'Satellite comparison'
  return 'TerraLink'
}
