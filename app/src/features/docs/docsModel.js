/**
 * What the /docs page and its editor need to know that is not drawing: how the sections are grouped, what a "closed" answer
 * from the server means, the copy the page shows when there is no server, search, and the dates in the schedule form.
 * Plain functions with no React and no imports of the app's aliases, so the Node tests run them.
 */
import API_LIST from './apiList.json' with { type: 'json' }
import SNAPSHOT from './docsSnapshot.json' with { type: 'json' }
import { plainText } from './parseMarkdown.js'

export const GROUPS = [
  { id: 'pitch', label: 'Pitch deck', blurb: 'Why TerraLink exists, who it is for and where it is going.' },
  { id: 'technical', label: 'Technical documentation', blurb: 'How it is built, what it is made of and how it behaves.' },
]

/** What each count on the Traction block is called. Counts the server does not send are simply not shown. */
export const STAT_LABELS = {
  sites: 'Water bodies',
  reports: 'Resident reports',
  reports_verified: 'Reports verified',
  tasks: 'Field tasks',
  tasks_completed: 'Tasks completed',
  comparisons: 'Satellite comparisons',
  satellite_observations: 'Satellite measurements',
  waste_scans: 'Photo waste scans',
  volunteers: 'Approved volunteers',
  documents: 'Documents searchable',
}

const CLOSED = { docs_off: 'off', docs_not_yet: 'not_yet', docs_ended: 'ended' }

/**
 * What a feature's status means. From the server: live or not_set_up. From the saved snapshot (no server): demo (works in
 * the demo build), saved (the demo shows results the server saved) or server (needs the server).
 */
export const FEATURE_STATUS = {
  live: { label: 'Live', on: true },
  not_set_up: { label: 'Not set up', on: false },
  demo: { label: 'Works in this demo', on: true },
  saved: { label: 'Saved results', on: true },
  server: { label: 'Needs the server', on: false },
}

export const featureStatus = (status) => FEATURE_STATUS[status] ?? FEATURE_STATUS.not_set_up

/** How many features are on, and the words for it: "4 of 9 running" from the server, "6 of 11 work in this demo" without. */
export function featureSummary(live) {
  if (!live?.features?.length) return null
  const on = live.features.filter((feature) => featureStatus(feature.status).on).length
  return { on, total: live.features.length, text: `${on} of ${live.features.length} ${live.saved_at ? 'work in this demo' : 'running'}` }
}

export function groupSections(sections) {
  return GROUPS.map((group) => ({ ...group, sections: sections.filter((section) => section.group === group.id) })).filter((group) => group.sections.length)
}

/** If the server refused the page because it is off or outside its window, says which; otherwise null (a real error). */
export function closedNotice(error) {
  const state = error && error.status === 403 ? CLOSED[error.code] : undefined
  if (!state) return null
  return { state, message: error.message, opensAt: error.details?.opens_at ?? null, closesAt: error.details?.closes_at ?? null }
}

export function whenText(iso) {
  if (!iso) return ''
  const date = new Date(iso)
  if (Number.isNaN(date.getTime())) return ''
  return `${new Intl.DateTimeFormat('en-GB', { day: 'numeric', month: 'short', year: 'numeric', hour: 'numeric', minute: '2-digit', hour12: true, timeZone: 'Asia/Dhaka' }).format(date)} (Dhaka time)`
}

/** One sentence for the editor: what a visitor would get right now. */
export function describeState(settings) {
  if (!settings) return ''
  if (settings.state === 'off') return 'Switched off. Nobody can open the page.'
  if (settings.state === 'not_yet') return `Scheduled. It opens ${whenText(settings.visible_from)}.`
  if (settings.state === 'ended') return `Closed. It ended ${whenText(settings.visible_until)}.`
  if (settings.visible_until) return `Open to everyone now, until ${whenText(settings.visible_until)}.`
  if (settings.visible_from) return `Open to everyone now, since ${whenText(settings.visible_from)}.`
  return 'Open to everyone now.'
}

/**
 * The page as it is when there is no server to ask (the demo on a static host, or the server is unreachable): the text
 * that ships with the app, the counts the app can work out for itself, and the facts saved from the repository
 * (docsSnapshot.json, written by app/scripts/docs-data.mjs), marked with the date they were saved.
 */
export function builtInDocs(defaults, counts = {}, now = new Date(), snapshot = SNAPSHOT, activity = null) {
  return {
    builtIn: true,
    sections: defaults.sections.map(({ id, title, group, body }) => ({ id, title, group, body })),
    team: teamFrom(defaults.team),
    live: {
      generated_at: now.toISOString(),
      saved_at: snapshot?.generated_at ?? null,
      commit: snapshot?.commit ?? null,
      version: API_LIST.version ?? null,
      stats: counts,
      activity,
      features: snapshot?.features ?? null,
      models: snapshot?.models ?? null,
      api: null,
      api_total: API_LIST.api_total ?? null,
      api_public: API_LIST.api_public ?? null,
    },
    settings: { enabled: true, state: 'open', visible_from: null, visible_until: null },
  }
}

function teamFrom(people = []) {
  return people.map((person, index) => ({ id: `built-in-${index}`, name: person.name, role: person.role, email: person.email ?? '', photo: person.photo ?? null, photo_version: null }))
}

/** The team the server holds, or, until someone adds people in the editor, the names that ship with the app. */
/**
 * The API's endpoints: from the running server when it answered, otherwise the list saved from the server's own code
 * (apiList.json, written by server/scripts/export_api_list.py), so the page always shows the real endpoints.
 */
export function endpointList(live) {
  const from = live?.api ? live : API_LIST
  return { groups: from.api, total: from.api_total, open: from.api_public, saved: !live?.api }
}

/** A path on this site works under any base path the app is served from; an https address is used as it is. */
export function assetUrl(src, base = import.meta.env?.BASE_URL ?? '/') {
  return src.startsWith('/') ? `${base.replace(/\/?$/, '/')}${src.slice(1)}` : src
}

export function teamToShow(team, fallback) {
  return team?.length ? team : teamFrom(fallback)
}

export function initialsOf(name) {
  const words = String(name ?? '').replace(/[.,]/g, ' ').split(/\s+/).filter(Boolean)
  const letters = words.length > 1 ? [words[0], words.at(-1)] : words
  return letters.map((word) => word[0]).join('').toUpperCase().slice(0, 2) || '?'
}

/** Where a team member's photo is: the server's address (with a version, so a new photo is fetched), or a file that ships with the app. */
export function photoUrl(apiUrl, person) {
  if (person.photo) return person.photo
  if (!person.photo_version || !apiUrl) return null
  return `${apiUrl.replace(/\/+$/, '')}/public/docs/team/${person.id}/photo?v=${person.photo_version}`
}

// --- the changelog -------------------------------------------------------------------------------------------------------

/** The merged pull requests from the saved snapshot, newest first, grouped by the day they were merged. */
export function changelogByDay(entries = SNAPSHOT.changelog ?? []) {
  const days = []
  for (const entry of [...entries].sort((a, b) => b.date.localeCompare(a.date) || b.number - a.number)) {
    const day = days.at(-1)
    if (day?.date === entry.date) day.entries.push(entry)
    else days.push({ date: entry.date, entries: [entry] })
  }
  return days
}

export const savedChangelog = () => ({ entries: SNAPSHOT.changelog ?? [], savedAt: SNAPSHOT.generated_at })

// --- activity over time ---------------------------------------------------------------------------------------------------

// The server counts the same series under the same names (ACTIVITY_SERIES in server/app/services/docs.py).
export const ACTIVITY_SERIES = [
  { key: 'reports', label: 'Reports sent' },
  { key: 'tasks_created', label: 'Tasks created' },
  { key: 'tasks_completed', label: 'Tasks completed' },
  { key: 'expenses', label: 'Costs recorded' },
]
const DAY = 86400000
const WEEK = 7 * DAY

/** Monday 00:00 UTC of the week a moment falls in. */
function weekStart(ms) {
  const date = new Date(ms)
  const sinceMonday = (date.getUTCDay() + 6) % 7
  return Date.UTC(date.getUTCFullYear(), date.getUTCMonth(), date.getUTCDate()) - sinceMonday * DAY
}

/**
 * Counts per week (Monday to Sunday, UTC) for the `weeks` weeks that end with the week of `end`, or of the latest date
 * given. `dates` maps each series key to a list of ISO moments; bad dates and dates outside the window are left out.
 * Returns null when there is nothing to count.
 */
export function weeklyActivity(dates, { weeks = 12, end = null } = {}) {
  const all = Object.values(dates ?? {}).flat().map((value) => Date.parse(value)).filter(Number.isFinite)
  if (!all.length) return null
  const last = end ? Date.parse(end) : Math.max(...all)
  const first = weekStart(last) - (weeks - 1) * WEEK
  const stop = weekStart(last) + WEEK
  const series = ACTIVITY_SERIES.map(({ key, label }) => {
    const counts = Array(weeks).fill(0)
    for (const value of dates[key] ?? []) {
      const ms = Date.parse(value)
      if (Number.isFinite(ms) && ms >= first && ms < stop) counts[Math.floor((ms - first) / WEEK)] += 1
    }
    return { key, label, counts, total: counts.reduce((sum, n) => sum + n, 0) }
  })
  return { weeks: Array.from({ length: weeks }, (_, i) => new Date(first + i * WEEK).toISOString().slice(0, 10)), end: new Date(last).toISOString(), series }
}

/** The moments each series counts, read from the demo workspace the browser holds. */
export function activityDates({ reports = [], tasks = [], expenses = [] } = {}) {
  return {
    reports: reports.map((report) => report.createdAt).filter(Boolean),
    tasks_created: tasks.map((task) => task.createdAt).filter(Boolean),
    tasks_completed: tasks.filter((task) => task.status === 'completed').map((task) => task.completedAt ?? task.resolution?.at).filter(Boolean),
    expenses: expenses.map((expense) => expense.createdAt ?? expense.date).filter(Boolean),
  }
}

// --- service status, checked from the reader's browser ------------------------------------------------------------------

export const SLOW_MS = 1500
export const CHECK_TIMEOUT_MS = 8000

/** The server's health check sits at its root, next to /api/v1. */
export function readyUrl(apiUrl) {
  return apiUrl ? `${apiUrl.replace(/\/+$/, '').replace(/\/api\/v\d+$/, '')}/ready` : null
}

/**
 * What the page checks, each time it opens, from the reader's own browser: the services the demo needs. `kind` says how:
 * fetch (a small request whose answer must be OK), image (a map tile that must load) or off (nothing to check here).
 */
export function serviceChecks({ apiUrl, base = '/' } = {}) {
  const site = base.replace(/\/?$/, '/')
  const ready = readyUrl(apiUrl)
  return [
    { id: 'web', name: 'This website', detail: 'The app and this page, served by Vercel', kind: 'fetch', url: `${site}favicon.svg` },
    { id: 'atlas', name: 'Water atlas data', detail: 'District and Dhaka files that ship with the app', kind: 'fetch', url: `${site}atlas/country.json`, method: 'HEAD' },
    { id: 'sat', name: 'Satellite search', detail: 'Earth Search (Element 84), where the browser finds Sentinel-2 scenes', kind: 'fetch', url: 'https://earth-search.aws.element84.com/v1/' },
    { id: 'imagery', name: 'Map imagery', detail: 'Esri World Imagery, the aerial photos under the maps', kind: 'image', url: 'https://server.arcgisonline.com/ArcGIS/rest/services/World_Imagery/MapServer/tile/12/1769/3076' },
    ready
      ? { id: 'api', name: 'TerraLink API', detail: 'The server: database, models, emails', kind: 'fetch', url: ready }
      : { id: 'api', name: 'TerraLink API', detail: 'Not connected in this build. The demo runs without it.', kind: 'off' },
  ]
}

/** A finished check in words: up, slow (answered, but took 1.5 s or more), down (failed or timed out), or off. */
export function checkState({ ok, ms, off = false }) {
  if (off) return 'off'
  if (!ok) return 'down'
  return ms >= SLOW_MS ? 'slow' : 'up'
}

/** One line for all the checks, for the header: the worst state wins, and a service that is off does not count against it. */
export function statusSummary(results) {
  const list = Object.values(results ?? {})
  if (!list.length || list.some((r) => r.state === 'checking')) return { state: 'checking', text: 'Checking services…' }
  const down = list.filter((r) => r.state === 'down')
  const slow = list.filter((r) => r.state === 'slow')
  if (down.length) return { state: 'down', text: down.length === 1 ? `${down[0].name} is down` : `${down.length} services down` }
  if (slow.length) return { state: 'slow', text: slow.length === 1 ? `${slow[0].name} is slow` : `${slow.length} services slow` }
  // A service that is not connected (the demo runs without the API) is not a fault, but "all services up" would claim it is there.
  return { state: 'up', text: list.some((r) => r.state === 'off') ? 'All connected services up' : 'All services up' }
}

const WORDS_PER_MINUTE = 200

/** Minutes to read some Markdown at an ordinary pace, at least 1. Diagrams and live blocks do not count as words. */
export function readingMinutes(markdown) {
  const words = plainText(markdown).split(/\s+/).filter(Boolean).length
  return Math.max(1, Math.round(words / WORDS_PER_MINUTE))
}

/** Each part of the page with how many sections it has and how long it takes to read, for the two ways in at the top. */
export function partsSummary(sections) {
  return GROUPS.map((group) => {
    const inGroup = sections.filter((section) => section.group === group.id)
    const words = inGroup.map((section) => section.body).join('\n\n')
    return { ...group, count: inGroup.length, minutes: inGroup.length ? readingMinutes(words) : 0, first: inGroup[0]?.id ?? null }
  }).filter((part) => part.count)
}

/** For each section, the one to read next in page order (null for the last), and whether that one starts a new part. */
export function nextSections(sections) {
  const out = {}
  sections.forEach((section, index) => {
    const next = sections[index + 1]
    out[section.id] = next ? { id: next.id, title: next.title, newPart: next.group !== section.group ? GROUPS.find((g) => g.id === next.group)?.label ?? null : null } : null
  })
  return out
}

/** Sections whose title or text contains every word typed, in page order, each with a short line around the first hit. */
export function searchSections(sections, query) {
  const terms = String(query ?? '').toLowerCase().split(/\s+/).filter(Boolean)
  if (!terms.length) return sections.map((section) => ({ section, snippet: '' }))
  const hits = []
  for (const section of sections) {
    const text = plainText(section.body)
    const haystack = `${section.title} ${text}`.toLowerCase()
    if (!terms.every((term) => haystack.includes(term))) continue
    const at = text.toLowerCase().indexOf(terms[0])
    const from = Math.max(0, at - 50)
    hits.push({ section, snippet: at < 0 ? '' : `${from > 0 ? '…' : ''}${text.slice(from, from + 150)}${from + 150 < text.length ? '…' : ''}` })
  }
  return hits
}

// --- the schedule form ---------------------------------------------------------------------------------------------

const pad = (n) => String(n).padStart(2, '0')

/** A moment as a <input type="datetime-local"> wants it (in the device's own time zone), or '' for none. */
export function toDateTimeLocal(iso) {
  if (!iso) return ''
  const date = new Date(iso)
  if (Number.isNaN(date.getTime())) return ''
  return `${date.getFullYear()}-${pad(date.getMonth() + 1)}-${pad(date.getDate())}T${pad(date.getHours())}:${pad(date.getMinutes())}`
}

/** What the form holds as a moment with its zone (what the server insists on), or null for none. */
export function fromDateTimeLocal(value) {
  if (!value) return null
  const date = new Date(value)
  return Number.isNaN(date.getTime()) ? null : date.toISOString()
}

/** Why the schedule cannot be saved, in words, or '' if it can. */
export function windowProblem(fromLocal, untilLocal) {
  const from = fromDateTimeLocal(fromLocal)
  const until = fromDateTimeLocal(untilLocal)
  if ((fromLocal && !from) || (untilLocal && !until)) return 'Enter a complete date and time.'
  if (from && until && new Date(until) <= new Date(from)) return 'The page must close after it opens.'
  return ''
}
