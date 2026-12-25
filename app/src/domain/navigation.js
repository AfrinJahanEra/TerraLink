import { can } from './access'

/** Every workspace page and who may open it. Route guards and page titles read from this list. */
const PAGES = [
  { label: 'Reports', path: '/community', permission: 'community.view' },
  { label: 'Sites', path: '/sites', permission: 'sites.view' },
  { label: 'Lake review', matchPrefix: '/sites/', permission: 'sites.review' },
  { label: 'Satellite comparison', matchPrefix: '/compare/', permission: 'measurement.run' },
  { label: 'Tasks', path: '/tasks', permission: 'tasks.view' },
  { label: 'Map', path: '/map', permission: 'map.directions' },
  { label: 'Budget', path: '/budget', permission: 'budget.view' },
  { label: 'Team', path: '/team', permission: 'team.view' },
  { label: 'Volunteers', path: '/volunteers', permission: 'volunteer.view' },
  { label: 'Documents', path: '/documents', permission: 'documents.manage' },
  { label: 'Docs page', path: '/docs/edit', permission: 'docs.manage' },
  { label: 'Water atlas', path: '/atlas', permission: 'atlas.view' },
]

/**
 * The tabs in the top bar, in the order they are used: a report comes in and is reviewed (report, satellite
 * comparison and review all happen on the Reports page), work is assigned and tracked, costs are approved, the
 * lakes are kept, people are managed. A field coordinator gets Tasks and Map (the way to their lakes). Everyone
 * gets the water atlas last.
 *
 * `match` lists exact paths, or prefixes ending in "/". What is waiting on each shows in the bell, not on the tabs.
 */
export const TABS = [
  { label: 'Reports', path: '/community', match: ['/community'], permission: 'community.view' },
  { label: 'Tasks', path: '/tasks', match: ['/tasks'], permission: 'tasks.view' },
  { label: 'Map', path: '/map', match: ['/map'], permission: 'map.directions' },
  { label: 'Budget', path: '/budget', match: ['/budget'], permission: 'budget.view' },
  { label: 'Sites', path: '/sites', match: ['/sites', '/sites/', '/compare/'], permission: 'sites.view' },
  { label: 'Team', path: '/team', match: ['/team'], permission: 'team.view' },
  { label: 'Volunteers', path: '/volunteers', match: ['/volunteers'], permission: 'volunteer.view' },
  { label: 'Documents', path: '/documents', match: ['/documents'], permission: 'documents.manage' },
  { label: 'Docs page', path: '/docs/edit', match: ['/docs/edit'], permission: 'docs.manage' },
  { label: 'Atlas', path: '/atlas', match: ['/atlas'], permission: 'atlas.view' },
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
