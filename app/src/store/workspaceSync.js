/**
 * Keeps one copy of GET /workspace fresh. No React in here, so it is tested on its own.
 *
 * The server answers 304 when nothing changed (the ETag matches), so polling is cheap. Two rules keep the screen honest:
 * a response that was asked for before a newer one was applied is dropped (requests can finish out of order), and a failed
 * poll keeps showing the last good copy instead of blanking the app.
 */
export const EMPTY_WORKSPACE = {
  siteUpdates: {},
  decisions: {},
  tasks: [],
  teamMembers: [],
  siteBudgets: {},
  expenses: [],
  meetings: [],
  communityReports: [],
  comparisons: [],
  notificationLogs: [],
  customSites: [],
}

/** The server sends every key; this only guards against an older server that lacks one. */
export function fromServer(data) {
  return { ...EMPTY_WORKSPACE, ...data }
}

/**
 * The admin gets no programme records (the server refuses /workspace), only the team list. Its rows become the frontend's member
 * shape, plus what the admin's screens need: who can sign in, with what role, and how many tasks are open.
 */
export function adminShape(rows) {
  return {
    ...EMPTY_WORKSPACE,
    teamMembers: rows.map((row) => ({
      id: row.id,
      name: row.name,
      initials: row.initials,
      role: row.job_title,
      email: row.email,
      availability: row.availability,
      capacity: row.capacity,
      appRole: row.role,
      canSignIn: row.can_sign_in,
      deactivated: row.deactivated,
      hasLogin: row.has_login,
      openTasks: row.open_tasks,
      managerId: row.manager_id ?? null,
      canBeAssigned: row.role === 'coordinator' && row.can_sign_in && !row.deactivated,
    })),
  }
}

const STATUS_OF_STAGE = { submitted: 'pending', under_review: 'under_review', verified: 'verified', action_taken: 'verified', resolved: 'verified', rejected: 'rejected' }
const STATUS_OF_GROUP = { stable: 'no_change', attention: 'needs_review', neutral: 'insufficient_data' }

/**
 * What a resident without an account sees: every lake with its public group, and the reports with no name, contact or notes.
 * The records are made to look like the workspace's, so the public pages run unchanged; `stage` is the server's word for how far
 * a report has got, and the pages prefer it to working it out from tasks the resident cannot see.
 */
export function publicShape({ sites, reports, mine, own = [] }) {
  const own_ = new Map(mine.map((item) => [item.id, item]))
  const onList = new Set(reports.map((report) => report.id))
  // A report this browser sent that the public list leaves out (a rejected one) is still the sender's to follow. One the server no
  // longer answers for is left out: a report merged into another is followed through that one, which "mine" names instead.
  const sent = own.filter((entry) => !onList.has(entry.id) && own_.has(entry.id)).map((entry) => ({
    id: entry.id, site_id: entry.siteId ?? null, category: entry.category, observed_at: entry.observedAt, stage: 'submitted', latitude: entry.latitude, longitude: entry.longitude, photo_ids: [], description: entry.description,
  }))
  return {
    ...EMPTY_WORKSPACE,
    siteUpdates: Object.fromEntries(sites.map((site) => [site.id, { status: STATUS_OF_GROUP[site.public_group] ?? 'insufficient_data' }])),
    // A lake the manager added is drawn like any other: without this the public pages knew only the five reference lakes.
    customSites: sites.filter((site) => site.is_custom).map((site) => ({
      body: { id: site.id, name: site.name, location: site.location, areaHa: site.area_ha, center: site.center, bbox: site.bbox ?? [], ring: site.outline, holes: site.holes ?? [] },
      status: STATUS_OF_GROUP[site.public_group] ?? 'insufficient_data',
      reviewNote: '',
      boundarySource: site.boundary_source ?? '',
      plannedBudget: 0,
      createdBy: '',
    })),
    communityReports: [...reports, ...sent].map((report) => {
      const stage = own_.get(report.id)?.stage ?? report.stage
      const note = own_.get(report.id)?.note
      const at = `${String(report.observed_at).slice(0, 10)}T00:00:00+06:00`
      return {
        id: report.id,
        siteId: report.site_id,
        category: report.category,
        description: report.description ?? '',
        latitude: report.latitude,
        longitude: report.longitude,
        observedAt: at,
        createdAt: at,
        status: STATUS_OF_STAGE[stage] ?? 'pending',
        stage,
        photos: report.photo_ids.map((id) => ({ id })),
        // What the photo check found, when there was one: Explore shows it on the report.
        ...(report.ai_analysis ? { aiAnalysis: report.ai_analysis } : {}),
        reporter: { name: '', email: '', contact: '' },
        // Followed from this browser: sent from it, joined with a photo, or merged into from a report sent from it.
        ...(own_.has(report.id) ? { yours: true } : {}),
        // An empty author reads as the reporter (shown as "You" to the sender), so the reviewer's note is named for what it is.
        history: note ? [{ id: `h-${report.id}-note`, status: STATUS_OF_STAGE[stage] ?? 'pending', by: 'The reviewer', at, note }] : [],
      }
    }),
  }
}

/** A resident's own report may not be on the public list (a rejected one is not); it is shown from what "mine" says. */
export async function loadPublic(api, own) {
  const tokens = own.map((entry) => entry.token)
  const [sites, reports, mine] = await Promise.all([
    api.get('/public/sites'),
    api.get('/public/reports'),
    tokens.length ? api.get(`/public/reports/mine?tokens=${tokens.map(encodeURIComponent).join(',')}`) : [],
  ])
  return { status: 200, data: { sites, reports, mine, own }, etag: null }
}

export function createWorkspaceSync({ api, onData, onError, path = '/workspace', shape = fromServer, load = null }) {
  let etag = null
  let asked = 0
  let applied = 0
  let stopped = false

  async function refresh() {
    if (stopped) return false
    asked += 1
    const mine = asked
    try {
      const result = load ? await load() : await api.request('GET', path, { headers: etag ? { 'If-None-Match': etag } : {} })
      if (stopped) return false
      if (mine < applied) return false // a later request already showed newer data
      applied = mine
      if (result.status === 304) {
        onError?.(null)
        return false
      }
      etag = result.etag
      onData(shape(result.data))
      onError?.(null)
      return true
    } catch (error) {
      if (!stopped) onError?.(error)
      return false
    }
  }

  return {
    refresh,
    /** After the person changes something: ask again at once, whatever the ETag says. */
    refreshNow() {
      etag = null
      return refresh()
    },
    stop() {
      stopped = true
    },
  }
}
