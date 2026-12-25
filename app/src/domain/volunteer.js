/**
 * Volunteers: what each stage means, what the form still needs, and how certificates read. Pure functions, so they are
 * tested in Node. The rules themselves (who may ask, who may be assigned) are enforced by the server; this only words them.
 */

/** Where a volunteer is in the process, as the volunteer and the admin each read it. */
export const VOLUNTEER_STATUS = {
  draft: { label: 'Not sent yet', tone: 'neutral', volunteer: 'Fill in your details, then send your request to the admin.', admin: 'Has not asked yet.' },
  pending: { label: 'Waiting for the admin', tone: 'amber', volunteer: 'Your request is with the admin. You can still change your details and lakes.', admin: 'Waiting for your answer.' },
  approved: { label: 'Added to the system', tone: 'brandDeep', volunteer: 'You are added. The project manager can assign you to the lakes you marked.', admin: 'Added to the system.' },
  rejected: { label: 'Not added yet', tone: 'rose', volunteer: 'The admin could not add you this time. Read the note, update your details and send your request again.', admin: 'Turned down; the volunteer can ask again.' },
  suspended: { label: 'Paused', tone: 'slate', volunteer: 'Your volunteer access has been paused. Please contact the admin.', admin: 'Access paused.' },
}

/** What stops a volunteer asking, in the words of the checklist. The keys are the server's (`missing`). */
export const FORM_STEPS = [
  { id: 'phone', label: 'Phone number', keys: ['phone'] },
  { id: 'district', label: 'District where you live', keys: ['district'] },
  { id: 'area', label: 'Area or neighbourhood', keys: ['area'] },
  { id: 'experience', label: 'Earlier volunteering (or none)', keys: ['has_experience', 'experience'] },
  { id: 'sites', label: 'At least one lake', keys: ['sites'] },
]

/**
 * What the form (as it is on screen, saved or not) still needs, as the server's keys. The server decides in the end; this
 * lets the checklist follow the volunteer as they type.
 */
export function missingFromDraft(draft, sites) {
  const filled = (value) => Boolean(String(value ?? '').trim())
  const missing = ['phone', 'district', 'area'].filter((key) => !filled(draft[key]))
  if (draft.has_experience === null || draft.has_experience === undefined) missing.push('has_experience')
  else if (draft.has_experience && !filled(draft.experience)) missing.push('experience')
  if (!sites.length) missing.push('sites')
  return missing
}

/** The checklist for the form: each step done or not, and how many are done. */
export function formProgress(form) {
  const missing = new Set(form?.missing ?? FORM_STEPS.flatMap((step) => step.keys))
  const steps = FORM_STEPS.map((step) => ({ ...step, done: !step.keys.some((key) => missing.has(key)) }))
  return { steps, done: steps.filter((step) => step.done).length, total: steps.length, complete: steps.every((step) => step.done) }
}

/** Can the volunteer press "Send my request to the admin" now (the form is whole and nothing is waiting or settled)? */
export function canAsk(form) {
  return Boolean(form) && ['draft', 'rejected'].includes(form.status) && formProgress(form).complete
}

export const MILESTONES = [5, 10, 25]

/** The next milestone certificate and how many more contributions it takes, or null after the last. */
export function nextMilestone(contributed) {
  const next = MILESTONES.find((goal) => goal > contributed)
  return next ? { goal: next, remaining: next - contributed } : null
}

export const ASSIGNMENT_STATUS = {
  offered: { label: 'Waiting for your answer', tone: 'amber' },
  accepted: { label: 'Accepted', tone: 'brand' },
  declined: { label: 'Declined', tone: 'slate' },
  completed: { label: 'Completed', tone: 'brandDeep' },
  cancelled: { label: 'Cancelled', tone: 'slate' },
}

/** What the project manager can do with an assignment in each state. */
export function assignmentActions(assignment) {
  return {
    complete: assignment.status === 'accepted',
    cancel: ['offered', 'accepted'].includes(assignment.status),
  }
}

/** The address anyone can open to check a certificate. */
export const verifyUrl = (origin, code) => `${origin.replace(/\/$/, '')}/verify/${encodeURIComponent(code)}`

/** How many lakes of each kind a volunteer marked, for the admin's list. */
export function siteSummary(sites) {
  const available = sites.filter((site) => site.kind === 'available').length
  const interested = sites.filter((site) => site.kind === 'interested').length
  return [available && `${available} available`, interested && `${interested} interested`].filter(Boolean).join(' · ') || 'No lakes'
}

/** Lakes the volunteer has not marked yet, in the order given. */
export const unmarkedSites = (allSites, chosen) => allSites.filter((site) => !chosen.some((choice) => choice.site_id === site.id))

/** The lake list with one lake's choice changed. `kind` null removes it. */
export function withChoice(chosen, siteId, kind) {
  const rest = chosen.filter((choice) => choice.site_id !== siteId)
  return kind ? [...rest, { site_id: siteId, kind, note: chosen.find((choice) => choice.site_id === siteId)?.note ?? null }] : rest
}

/** The body PUT /me/volunteer/sites takes. */
export const sitesBody = (chosen) => ({ sites: chosen.map((choice) => ({ site_id: choice.site_id, kind: choice.kind, note: choice.note || null })) })
