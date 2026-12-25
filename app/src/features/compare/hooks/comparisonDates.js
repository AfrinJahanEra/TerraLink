// Same time of year, one year apart, in the dry season when Bangladesh has the fewest clouds.
export const DEFAULT_DATES = { from: '2025-02-15', to: '2026-02-15', windowDays: 15 }
/** How many days either side of each date a scene may come from. */
export const SCENE_WINDOWS = [7, 15, 30, 60]

const isoDay = (observation) => observation?.requestedDate || (typeof observation?.acquiredAt === 'string' ? observation.acquiredAt.slice(0, 10) : '')

/**
 * Resolves the date pair to compare for a site: URL params first, then the site's latest saved comparison
 * (so the site page and compare page never disagree on which measurement they show), then DEFAULT_DATES.
 */
export function resolveComparisonDates(site, searchParams) {
  const fromParam = searchParams?.get?.('from')
  const toParam = searchParams?.get?.('to')
  const windowParam = Number(searchParams?.get?.('w'))

  const saved = site?.measured
  const savedFrom = isoDay(saved?.earlier)
  const savedTo = isoDay(saved?.later)
  const savedWindow = Number(saved?.earlier?.windowDays)

  const useSaved = !fromParam && !toParam && Boolean(savedFrom && savedTo)
  const fallbackWindow = useSaved && SCENE_WINDOWS.includes(savedWindow) ? savedWindow : DEFAULT_DATES.windowDays

  return {
    from: fromParam || (useSaved ? savedFrom : DEFAULT_DATES.from),
    to: toParam || (useSaved ? savedTo : DEFAULT_DATES.to),
    windowDays: SCENE_WINDOWS.includes(windowParam) ? windowParam : fallbackWindow,
  }
}

/** Builds a safe `/compare/:siteId` link for a site's saved comparison, falling back to acquisition dates. */
export function comparisonLinkFor(site) {
  const saved = site?.measured
  const from = isoDay(saved?.earlier)
  const to = isoDay(saved?.later)
  if (!from || !to) return `/compare/${site.id}`
  const windowDays = SCENE_WINDOWS.includes(Number(saved?.earlier?.windowDays)) ? Number(saved.earlier.windowDays) : DEFAULT_DATES.windowDays
  return `/compare/${site.id}?from=${from}&to=${to}&w=${windowDays}`
}
