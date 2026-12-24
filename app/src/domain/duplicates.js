/**
 * The "same problem?" step of the report form: open reports close to the new pin that may show the problem again.
 * No React and no `@` imports, so it is tested on its own. The server checks again (within 100 m) when a resident
 * adds their photo to one of these reports, because GPS drifts.
 */
import { distanceMeters } from '../shared/utils/geo.js'
import { categoryRequiresWaste } from './reportRules.js'

export const DUPLICATE_RADIUS_M = 50
export const DUPLICATE_WINDOW_DAYS = 30
export const MAX_SUGGESTIONS = 3

const OPEN = ['pending', 'under_review', 'verified']
const DAY_MS = 24 * 60 * 60 * 1000

const lower = (value) => String(value).toLowerCase()
// Form fields hold strings, and Number('') is 0: an empty field is no coordinate, not the equator.
const coordinate = (value) => (value === '' || value == null ? NaN : Number(value))

/** Still waiting for the team: not fixed, not closed, not folded into another report. */
function isOpen(report) {
  return OPEN.includes(report.status) && !report.resolved && report.stage !== 'resolved' && !report.mergedInto
}

/**
 * Up to three open reports of the same kind within 50 m, sent in the last 30 days, whose photos the AI did not clear.
 * Those that share a waste type with the new photos come first, then the nearest.
 * Each match is `{ report, metres, daysAgo, sharedTypes }`.
 */
export function findNearbyOpenReports({ latitude, longitude, category, types = [] }, reports, { now = Date.now() } = {}) {
  const lat = coordinate(latitude)
  const lon = coordinate(longitude)
  if (!Number.isFinite(lat) || !Number.isFinite(lon) || !category) return []
  const wanted = new Set(types.map(lower))
  const matches = []
  for (const report of reports ?? []) {
    if (report.category !== category || !isOpen(report) || (categoryRequiresWaste(category) && report.aiAnalysis?.hasWaste === false)) continue
    const point = [coordinate(report.latitude), coordinate(report.longitude)]
    if (!point.every(Number.isFinite)) continue
    const metres = distanceMeters([lat, lon], point)
    const sent = Date.parse(report.createdAt ?? report.observedAt)
    if (metres > DUPLICATE_RADIUS_M || !Number.isFinite(sent)) continue
    const daysAgo = Math.max(0, Math.floor((now - sent) / DAY_MS))
    if (daysAgo > DUPLICATE_WINDOW_DAYS) continue
    const sharedTypes = (report.aiAnalysis?.types ?? []).filter((type) => wanted.has(lower(type)))
    matches.push({ report, metres: Math.round(metres), daysAgo, sharedTypes })
  }
  return matches
    .sort((a, b) => b.sharedTypes.length - a.sharedTypes.length || a.metres - b.metres)
    .slice(0, MAX_SUGGESTIONS)
}

/** "today", "yesterday" or "5 days ago". */
export function daysAgoLabel(days) {
  if (days <= 0) return 'today'
  if (days === 1) return 'yesterday'
  return `${days} days ago`
}

/**
 * Every description on a report, to show one below another: the report's own first, then each resident who added a photo or
 * whose report was merged into it, oldest first. `who` is the person where the record carries one (the manager's view).
 */
export function reportDescriptions(report) {
  const own = { description: report.description ?? '', at: report.createdAt ?? report.observedAt ?? null, who: report.reporter ?? null }
  const others = [...(report.followers ?? [])]
    // By the moment, not the text: the times may carry different offsets ("Z", "+06:00").
    .sort((a, b) => (Date.parse(a.at) || 0) - (Date.parse(b.at) || 0))
    .map((follower) => ({ description: follower.description ?? '', at: follower.at ?? null, who: follower }))
  return [own, ...others]
}
