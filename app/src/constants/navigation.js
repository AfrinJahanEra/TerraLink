import { can } from './access'

/** Every workspace page and who may open it. Route guards and page titles read from this list. */
const PAGES = [
  { label: 'Reports', path: '/community', permission: 'community.view' },
  { label: 'Sites', path: '/sites', permission: 'sites.view' },
  { label: 'Lake review', matchPrefix: '/sites/', permission: 'sites.review' },
  { label: 'Satellite comparison', matchPrefix: '/compare/', permission: 'measurement.run' },
  { label: 'Tasks', path: '/tasks', permission: 'tasks.view' },
  { label: 'Budget', path: '/budget', permission: 'budget.view' },
  { label: 'Team', path: '/team', permission: 'team.view' },
  { label: 'Progress reports', path: '/reports', permission: 'reports.view' },
]

/**
 * The tabs in the top bar, in the order the work happens: a report comes in and is reviewed (report,
 * satellite comparison and review all happen on the Reports page), the lakes are kept, work is assigned
 * and tracked, costs are approved, people are managed.
 *
 * `match` lists exact paths, or prefixes ending in "/". `badge` names the count from `navBadges()`.
 */
export const TABS = [
  { label: 'Reports', path: '/community', match: ['/community'], permission: 'community.view', badge: 'reports' },
  { label: 'Sites', path: '/sites', match: ['/sites', '/sites/', '/compare/'], permission: 'sites.view', badge: 'siteReviews' },
  { label: 'Tasks', path: '/tasks', match: ['/tasks'], permission: 'tasks.view', badge: 'tasks' },
  { label: 'Budget', path: '/budget', match: ['/budget'], permission: 'budget.view', badge: 'costs' },
  { label: 'Team', path: '/team', match: ['/team'], permission: 'team.view' },
]

function pageAt(path) {
  return PAGES.find((page) => page.path === path || (page.matchPrefix && path.startsWith(page.matchPrefix)))
}

/** The page behind a path, or undefined for paths that are not workspace pages (redirects, unknown). */
export function pageForPath(path) {
  return pageAt(path)
}

export function canAccessPath(roleId, path) {
  const page = pageAt(path)
  if (!page) return true
  // A coordinator may open the read-only record of a site they have a task at, reached from the task.
  if (page.matchPrefix === '/sites/' && can(roleId, 'sites.assigned')) return true
  return can(roleId, page.permission)
}

/** The tabs a role may open, in order. */
export function getNavigationForRole(roleId) {
  return TABS.filter((tab) => can(roleId, tab.permission))
}

/** The tab to highlight for a path, from the tabs a role can see. */
export function activeTabFor(tabs, pathname) {
  return tabs.find((tab) => tab.match.some((entry) => (entry.endsWith('/') ? pathname.startsWith(entry) : pathname === entry)))
}

export function getPageTitle(pathname) {
  return pageAt(pathname)?.label ?? 'TerraLink'
}
