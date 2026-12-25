/**
 * What each AppProvider action does when the app runs against the TerraLink API: send the change to its endpoint, then fetch the
 * workspace again so every screen shows what the server now holds. The rules (who may do what, no self-review, reasons of at least
 * five characters, the budget arithmetic) are the server's; a refusal comes back as an ApiError whose message is already plain
 * English, and the page shows it the way it showed the local rule's message.
 *
 * Kept free of React so it can be tested with a fake client. Names, arguments and return values follow the local actions, so the
 * pages do not care which mode they run in.
 */
import { isServerPhotoId } from '../shared/services/serverPhotos.js'

const trim = (value) => (typeof value === 'string' ? value.trim() : value)
const isoDay = (value) => (value ? String(value).slice(0, 10) : value)

/** The frontend names a person; the API wants an id. Ids pass through, so callers can move to ids without a change here. */
export function memberIdFor(teamMembers, { id, name }) {
  if (id) return id
  const found = teamMembers.find((member) => member.name === name)
  if (!found) throw new Error('Choose a team member from the list.')
  return found.id
}

/** Only the fields that were given, in the API's names. A PATCH must not send what the person did not change. */
export function planBody(changes, teamMembers) {
  const body = {}
  if (changes.title !== undefined) body.title = trim(changes.title)
  if (changes.description !== undefined) body.description = trim(changes.description)
  if (changes.assigneeId || changes.assignee) body.assignee_id = memberIdFor(teamMembers, { id: changes.assigneeId, name: changes.assignee })
  if (changes.dueDate !== undefined) body.due_date = isoDay(changes.dueDate)
  if (changes.priority !== undefined) body.priority = changes.priority
  if (changes.estimatedCost !== undefined) body.estimated_cost = Number(changes.estimatedCost) || 0
  if (changes.notifications) {
    body.notify_email = Boolean(changes.notifications.email)
    body.notify_calendar = Boolean(changes.notifications.calendar)
  }
  return body
}

export function taskBody(task, teamMembers) {
  return {
    title: trim(task.title),
    description: trim(task.description) || null,
    site_id: task.siteId,
    report_id: task.reportId || null,
    // A task made from a satellite waste finding names it, so the finding is linked to the task and cannot be given a second.
    satellite_detection_id: task.satelliteDetectionId || null,
    assignee_id: memberIdFor(teamMembers, { id: task.assigneeId, name: task.assignee }),
    due_date: isoDay(task.dueDate),
    priority: task.priority ?? 'Medium',
    estimated_cost: Number(task.estimatedCost) || 0,
    notify_email: task.notifications?.email ?? true,
    notify_calendar: task.notifications?.calendar ?? true,
  }
}

/** A task made while reviewing a report: the report and its lake come from the report itself. */
export function draftBody(task, teamMembers) {
  const { report_id: reportId, ...draft } = taskBody(task, teamMembers) // eslint-disable-line no-unused-vars
  return draft
}

export function memberBody(member) {
  const body = {}
  if (member.name !== undefined) body.name = trim(member.name)
  if (member.email !== undefined) body.email = trim(member.email)
  // The frontend calls the job title `role` ("Field Coordinator"); the API calls it job_title.
  if (member.role !== undefined || member.jobTitle !== undefined) body.job_title = member.jobTitle ?? member.role
  if (member.availability !== undefined) body.availability = member.availability
  if (member.capacity !== undefined) body.capacity = member.capacity === '' || member.capacity === null ? null : Number(member.capacity)
  return body
}

/** Only what the admin changed: a PATCH that names an untouched field would re-run its checks for nothing. */
export function accountBody(changes) {
  const body = {}
  if (changes.role !== undefined) body.role = changes.role
  if (changes.canSignIn !== undefined) body.can_sign_in = changes.canSignIn
  if (changes.deactivated !== undefined) body.deactivated = changes.deactivated
  // null is a real value here: "every manager".
  if (changes.managerId !== undefined) body.manager_id = changes.managerId || null
  return body
}

/** The ids the server made for these photos (the local demo's own ids are left out). */
const serverIds = (photos) => (photos ?? []).map((photo) => photo.id).filter(isServerPhotoId)

export function reportBody(report) {
  return {
    category: report.category,
    description: trim(report.description),
    location: { lat: report.latitude, lon: report.longitude },
    observed_at: isoDay(report.observedAt),
    reporter_name: trim(report.reporter?.name) || null,
    reporter_contact: trim(report.reporter?.contact) || null,
    reporter_email: trim(report.reporter?.email) || null,
    // The photos were sent (and checked for waste) as they were picked; the report names them by the ids the server made.
    photo_ids: serverIds(report.photos),
    // The resident said "this is different" to an open report close by: a hint for the manager, who may merge the two.
    possible_duplicate_of: report.possibleDuplicateOf || null,
  }
}

/** Adding photos to a report of the same problem: where the resident stands, their photos, what they saw and how to reach them. */
export function joinBody(join) {
  return {
    location: { lat: join.latitude, lon: join.longitude },
    photo_ids: serverIds(join.photos),
    // Shown under the report's own description, with everyone else's.
    description: trim(join.description) || null,
    reporter_name: trim(join.reporter?.name) || null,
    reporter_contact: trim(join.reporter?.contact) || null,
    reporter_email: trim(join.reporter?.email) || null,
  }
}

export function expenseBody(expense) {
  return {
    task_id: expense.taskId || null,
    site_id: expense.taskId ? null : expense.siteId || null,
    category: expense.category,
    amount: Number(expense.amount),
    date: isoDay(expense.date),
    description: trim(expense.description),
    receipt_media_id: serverIds(expense.receiptPhotos)[0] ?? null,
    receipt_note: trim(expense.receiptNote) || null,
    top_up: expense.topUp ? { amount: Number(expense.topUp.amount), reason: trim(expense.topUp.reason) } : null,
  }
}

/** The pieces of an expense the pages read after saving it: whether it was accepted, and any extra-budget request. */
export function expenseResult(saved) {
  return {
    id: saved.id,
    approvalStatus: saved.approval_status,
    autoApproved: saved.auto_approved,
    topUp: saved.top_up ?? undefined,
  }
}

/** One line per invited person while the server sends their link: Queued until the history says Sent or Failed. */
export const queuedInvites = (guests) => guests.map((guest) => ({ id: guest.email, email: guest.email, recipient: guest.name ? `${guest.name} · ${guest.email}` : guest.email, status: 'Queued', detail: '', rowId: 0 }))

/** Brings those lines up to date from the communication history. Only entries newer than the one a line already shows count. */
export function inviteStatuses(lines, rows) {
  return lines.map((line) => {
    const newest = rows
      .filter((row) => row.id > line.rowId && (row.recipient === line.email || row.recipient.endsWith(` · ${line.email}`)))
      .sort((a, b) => b.id - a.id)[0]
    return newest ? { ...line, status: newest.status, detail: newest.detail, rowId: newest.id } : line
  })
}

const JOB_POLL_MS = 2000
const JOB_GIVE_UP_MS = 120000
const wait = (ms) => new Promise((resolve) => setTimeout(resolve, ms))

/**
 * The server's own measurement of the image near a date. It answers at once when it already has one, and otherwise queues a
 * job that takes a few seconds to a minute: this waits for it. The server saves the measurement it made itself, so what is
 * stored is exactly what its method produced, whatever this browser showed.
 */
export async function serverObservationId(api, siteId, observation, { sleep = wait, pollMs = JOB_POLL_MS, giveUpMs = JOB_GIVE_UP_MS } = {}) {
  const date = observation?.requestedDate || isoDay(observation?.acquiredAt)
  if (!date) throw new Error('This measurement has no date to save it under. Choose the dates again.')
  const answer = await api.post('/satellite/observations', { site_id: siteId, date, window_days: observation.windowDays ?? 15 })
  if (answer.status === 'cached') return answer.observation.id
  for (let waited = 0; waited < giveUpMs; waited += pollMs) {
    await sleep(pollMs)
    const job = await api.get(`/satellite/jobs/${answer.job_id}`)
    if (job.status === 'succeeded') {
      if (job.result?.observation_id) return job.result.observation_id
      throw new Error(`The server found no usable satellite image near ${date}. Try other dates.`)
    }
    if (job.status === 'failed') throw new Error(job.error || 'The satellite measurement failed. Try again in a moment.')
  }
  throw new Error('The server is still measuring the images. Try saving again in a minute.')
}

export function createApiActions({ api, refresh, teamMembers, rememberReport = () => {}, humanHeaders = () => ({}), offline = {}, polling = {} }) {
  /** Send a change, then pull the new workspace. The refresh failing must not turn a saved change into an error. */
  async function change(request) {
    const result = await request
    await refresh()
    return result
  }
  const unavailable = (message) => async () => {
    throw new Error(message)
  }

  return {
    recordDecision: (decision) => change(api.post(`/sites/${encodeURIComponent(decision.siteId)}/decisions`, { status: decision.status, note: trim(decision.note) })),
    revokeDecision: (siteId, reason) => change(api.post(`/sites/${encodeURIComponent(siteId)}/decisions/revoke`, { reason: trim(reason) })),

    /** Corrects the name or place of a lake that was added (the five reference lakes are fixed on the server). */
    updateSite: (siteId, changes) => change(api.patch(`/sites/${encodeURIComponent(siteId)}`, { name: trim(changes.name), location: trim(changes.location) })),

    async addSite(site) {
      const saved = await change(api.post('/sites', {
        name: trim(site.body.name),
        name_bn: trim(site.nameBn) || null,
        location: trim(site.body.location),
        type: site.type,
        authority: site.authority ? [site.authority].flat() : [],
        outline: site.body.ring,
        holes: site.body.holes ?? [],
        status: site.status || null,
        review_note: trim(site.reviewNote) || null,
        planned_budget: Number(site.plannedBudget) > 0 ? Number(site.plannedBudget) : null,
        baseline_media_id: isServerPhotoId(site.baselinePhotoId) ? site.baselinePhotoId : null,
      }))
      return saved.id
    },

    async submitReport(report) {
      const saved = await api.post('/public/reports', reportBody(report), humanHeaders())
      // The token is the sender's only way to follow the report; the rest lets it be shown even after it leaves the public list.
      rememberReport({ id: saved.id, token: saved.tracking_token, siteId: saved.site_id, category: report.category, description: trim(report.description), latitude: report.latitude, longitude: report.longitude, observedAt: isoDay(report.observedAt) })
      return { ...report, id: saved.id, siteId: saved.site_id ?? report.siteId ?? null, trackingToken: saved.tracking_token, status: 'pending' }
    },

    /**
     * The resident's problem was already reported: their photos join that report, and they follow it with a token of their own.
     * `join.target` is the report as the form showed it, so it can be remembered like one the resident sent.
     */
    async joinReport(reportId, join) {
      const saved = await api.post(`/public/reports/${encodeURIComponent(reportId)}/join`, joinBody(join), humanHeaders())
      const target = join.target ?? {}
      rememberReport({ id: saved.id, token: saved.tracking_token, siteId: saved.site_id, category: target.category, description: trim(target.description), latitude: target.latitude, longitude: target.longitude, observedAt: isoDay(target.observedAt) })
      return { ...target, id: saved.id, siteId: saved.site_id ?? target.siteId ?? null, trackingToken: saved.tracking_token, joined: true }
    },

    /** Folds a duplicate into the report it repeats. The server moves its photos, followers and tracking link. */
    mergeReport: (reportId, into) => change(api.post(`/reports/${encodeURIComponent(reportId)}/merge`, { into })),

    /** A manager enters a report for a resident without a smartphone. A photo is optional; nothing is kept for "my reports". */
    async enterReport(report) {
      const saved = await change(api.post('/reports', reportBody(report)))
      return saved.id
    },

    /** With a task, the server verifies the report and creates the task in one transaction. Resolves to { id, followUp } for that task. */
    async reviewReport(reportId, status, note, task = null) {
      const saved = await change(api.post(`/reports/${encodeURIComponent(reportId)}/review`, { status, note: trim(note) || null, task: task ? draftBody(task, teamMembers) : null }))
      if (!task) return null
      const newest = (saved.tasks ?? []).map((item) => item.id).sort((a, b) => Number(a.replace(/\D/g, '')) - Number(b.replace(/\D/g, ''))).at(-1)
      return { id: newest, followUp: Promise.resolve([]) }
    },

    /** Resolves to { id, followUp }: the server makes the id, and its emails are sent by the server (nothing to wait for here). */
    async createTask(task) {
      const saved = await change(api.post('/tasks', taskBody(task, teamMembers)))
      return { id: saved.id, followUp: Promise.resolve([]) }
    },

    updateTaskPlan: (taskId, changes) => change(api.patch(`/tasks/${encodeURIComponent(taskId)}/plan`, planBody(changes, teamMembers))),
    addTaskComment: (taskId, comment) => change(api.post(`/tasks/${encodeURIComponent(taskId)}/comments`, { body: trim(comment.text) })),
    setTaskStatus: (taskId, status, reason = '') => change(api.post(`/tasks/${encodeURIComponent(taskId)}/status`, { status, reason: trim(reason) || null })),
    /** Only the assigned coordinator sends proof. The photos were uploaded as they were picked; this names them. */
    submitCompletion: (taskId, submission) => change(api.post(`/tasks/${encodeURIComponent(taskId)}/submissions`, {
      summary: trim(submission.summary),
      completed_on: isoDay(submission.completedOn),
      follow_up: trim(submission.followUp) || null,
      expenses_status: submission.expensesStatus || null,
      location: submission.location ?? null,
      photo_ids: serverIds(submission.photos),
    })),
    reviewCompletion: (taskId, { decision, outcome, note }) => change(api.post(`/tasks/${encodeURIComponent(taskId)}/review`, { decision, outcome: decision === 'approved' ? outcome : null, note: trim(note) || null })),
    addTaskBudget: (taskId, amount, reason = '') => change(api.post(`/tasks/${encodeURIComponent(taskId)}/budget`, { amount: Number(amount), reason: trim(reason) || null })),

    async addExpense(expense) {
      return expenseResult(await change(api.post('/expenses', expenseBody(expense))))
    },
    reviewExpense: (expenseId, decision, note = '') => change(api.post(`/expenses/${encodeURIComponent(expenseId)}/review`, { decision, note: trim(note) || null })),
    setSiteBudget: (siteId, amount) => change(api.put(`/sites/${encodeURIComponent(siteId)}/budget`, { planned: Number(amount) })),

    addTeamMember: (member) => change(api.post('/team', memberBody(member))),
    updateTeamMember: (memberId, changes) => change(api.patch(`/team/${encodeURIComponent(memberId)}`, memberBody(changes))),

    /** The Google event is made by the browser before this; the API stores the meeting (and who is in it). */
    saveMeeting: (meeting) => change(api.post('/meetings', {
      title: meeting.title,
      agenda: trim(meeting.agenda) || null,
      date: isoDay(meeting.date),
      start_time: meeting.startTime,
      duration_minutes: Number(meeting.durationMinutes),
      site_id: meeting.siteId || null,
      task_id: meeting.taskId || null,
      guests: meeting.guests,
      meet_url: meeting.meetUrl || null,
      calendar_url: meeting.calendarUrl || null,
      google_event_id: meeting.googleEventId || null,
    })),

    changeMeeting: (meetingId, changes) => change(api.patch(`/meetings/${encodeURIComponent(meetingId)}`, {
      ...(changes.title !== undefined ? { title: trim(changes.title) } : {}),
      ...(changes.agenda !== undefined ? { agenda: trim(changes.agenda) } : {}),
      ...(changes.date !== undefined ? { date: isoDay(changes.date) } : {}),
      ...(changes.startTime !== undefined ? { start_time: changes.startTime } : {}),
      ...(changes.durationMinutes !== undefined ? { duration_minutes: Number(changes.durationMinutes) } : {}),
    })),
    cancelMeeting: (meetingId, reason) => change(api.post(`/meetings/${encodeURIComponent(meetingId)}/cancel`, { reason: trim(reason) || null })),

    /** The history rows about one meeting, for following its invitations as they go out. */
    meetingEmails: (meetingId) => api.get(`/communications?meeting=${encodeURIComponent(meetingId)}`),
    /** Sends the link again to the people it failed for. Resolves to { queued }. */
    resendInvitations: (meetingId) => change(api.post(`/meetings/${encodeURIComponent(meetingId)}/resend`)),

    /** The server writes and sends the reminder; the result shows in the task's history. */
    async emailTaskReminder(task) {
      const saved = await api.post(`/tasks/${encodeURIComponent(task.id)}/reminder`)
      return { status: 'Queued', channel: 'Email', recipient: `${saved.recipient} · ${saved.email}`, detail: '' }
    },

    // The admin's: sign-in belongs to the admin, not to the team record.
    createAccount: (account) => change(api.post('/admin/accounts', {
      email: trim(account.email),
      name: trim(account.name),
      role: account.role,
      job_title: account.jobTitle || null,
      delivery: account.delivery,
      // What the dialog asked for (availability and the most open tasks) is kept, not replaced by the server's defaults.
      availability: account.availability || null,
      capacity: account.capacity || null,
      password: account.delivery === 'password' ? account.password : null,
    })),
    changeAccount: (memberId, changes) => change(api.patch(`/admin/accounts/${encodeURIComponent(memberId)}`, accountBody(changes))),
    setAccountPassword: (memberId, password) => change(api.post(`/admin/accounts/${encodeURIComponent(memberId)}/password`, { password })),
    resendInvite: (memberId) => api.post(`/admin/accounts/${encodeURIComponent(memberId)}/invite`),

    async saveComparison(comparison) {
      if (!comparison?.siteId) throw new Error('Choose a water body first.')
      const [earlier, later] = await Promise.all([
        serverObservationId(api, comparison.siteId, comparison.earlier, polling),
        serverObservationId(api, comparison.siteId, comparison.later, polling),
      ])
      return change(api.post('/satellite/comparisons', { site_id: comparison.siteId, earlier_obs_id: earlier, later_obs_id: later }))
    },
    resetDemo: unavailable(offline.resetDemo ?? 'The demo cannot be reset from the app while it is connected to the server.'),
  }
}
