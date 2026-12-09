import assert from 'node:assert/strict'
import { test } from 'node:test'
import { publicShape } from '../workspaceSync.js'
import { accountBody, createApiActions, draftBody, expenseBody, expenseResult, memberBody, memberIdFor, planBody, reportBody, taskBody } from '../apiActions.js'

const team = [
  { id: 'u-1', name: 'Nusrat Jahan', role: 'Project Manager' },
  { id: 'u-2', name: 'Rahim Uddin', role: 'Field Coordinator' },
]

function actions(replies = {}) {
  const calls = []
  let refreshed = 0
  const respond = (method) => async (path, body) => {
    calls.push({ method, path, body })
    const reply = replies[`${method} ${path}`]
    if (reply instanceof Error) throw reply
    return reply ?? {}
  }
  const api = { get: respond('GET'), post: respond('POST'), put: respond('PUT'), patch: respond('PATCH') }
  const remembered = []
  const made = createApiActions({ api, refresh: async () => { refreshed += 1 }, teamMembers: team, rememberReport: (r) => remembered.push(r) })
  return { made, calls, remembered, refreshed: () => refreshed }
}

test('a name becomes the member id, and an id passes through', () => {
  assert.equal(memberIdFor(team, { name: 'Rahim Uddin' }), 'u-2')
  assert.equal(memberIdFor(team, { id: 'u-9', name: 'x' }), 'u-9')
  assert.throws(() => memberIdFor(team, { name: 'Nobody' }), /team member/)
})

test('a plan change sends only what changed, in the API names', () => {
  assert.deepEqual(planBody({ dueDate: '2026-12-20T00:00:00Z' }, team), { due_date: '2026-12-20' })
  assert.deepEqual(planBody({ assignee: 'Rahim Uddin', initials: 'RU', estimatedCost: '1500', notifications: { email: true, calendar: false } }, team), {
    assignee_id: 'u-2', estimated_cost: 1500, notify_email: true, notify_calendar: false,
  })
})

test('a new task carries the assignee id, not the name', () => {
  const body = taskBody({ title: ' Clear ', description: '', siteId: 'hatirjheel', assignee: 'Rahim Uddin', dueDate: '2026-12-20', estimatedCost: 900, reportId: 'RPT-001' }, team)
  assert.deepEqual(body, {
    title: 'Clear', description: null, site_id: 'hatirjheel', report_id: 'RPT-001', assignee_id: 'u-2', due_date: '2026-12-20',
    priority: 'Medium', estimated_cost: 900, notify_email: true, notify_calendar: true,
  })
})

test('a team member keeps the job title under job_title', () => {
  assert.deepEqual(memberBody({ name: 'A B', email: ' a@b.co ', role: 'Field Coordinator', capacity: '3' }), { name: 'A B', email: 'a@b.co', job_title: 'Field Coordinator', capacity: 3 })
  assert.deepEqual(memberBody({ availability: 'on_leave' }), { availability: 'on_leave' })
})

test('a report goes in with its pin and no photos yet', () => {
  const body = reportBody({ category: 'waste', description: ' Rubbish ', latitude: 23.7, longitude: 90.4, observedAt: '2026-12-01', reporter: { name: '', contact: '017', email: '' } })
  assert.deepEqual(body.location, { lat: 23.7, lon: 90.4 })
  assert.deepEqual([body.reporter_name, body.reporter_contact, body.photo_ids], [null, '017', []])
})

test('a lake-level expense names the lake, a task expense lets the task decide', () => {
  assert.equal(expenseBody({ siteId: 'a', category: 'labour', amount: '5', date: '2026-12-01', description: 'x' }).site_id, 'a')
  assert.equal(expenseBody({ taskId: 'TL-1', siteId: 'a', category: 'labour', amount: '5', date: '2026-12-01', description: 'x' }).site_id, null)
  assert.deepEqual(expenseBody({ taskId: 'TL-1', category: 'labour', amount: '5', date: '2026-12-01', description: 'x', topUp: { amount: '3', reason: ' fuel ' } }).top_up, { amount: 3, reason: 'fuel' })
})

test('what a page reads after an expense is saved', () => {
  assert.deepEqual(expenseResult({ id: 'EXP-9', approval_status: 'pending', auto_approved: false, top_up: { amount: 4, reason: 'r' } }), {
    id: 'EXP-9', approvalStatus: 'pending', autoApproved: false, topUp: { amount: 4, reason: 'r' },
  })
})

test('a change is sent, then the workspace is fetched again', async () => {
  const { made, calls, refreshed } = actions()
  await made.setTaskStatus('TL-5', 'blocked', ' road closed ')
  assert.deepEqual(calls, [{ method: 'POST', path: '/tasks/TL-5/status', body: { status: 'blocked', reason: 'road closed' } }])
  assert.equal(refreshed(), 1)
})

test("a refusal reaches the page and nothing is refetched", async () => {
  const refusal = Object.assign(new Error('You cannot review work you submitted yourself.'), { status: 409 })
  const { made, refreshed } = actions({ 'POST /tasks/TL-5/review': refusal })
  await assert.rejects(made.reviewCompletion('TL-5', { decision: 'approved', outcome: 'resolved', note: 'ok' }), /yourself/)
  assert.equal(refreshed(), 0)
})

test('a returned review sends no outcome', async () => {
  const { made, calls } = actions()
  await made.reviewCompletion('TL-5', { decision: 'returned', outcome: 'resolved', note: ' redo ' })
  assert.deepEqual(calls[0].body, { decision: 'returned', outcome: null, note: 'redo' })
})

test('creating a task answers with the server id and no browser follow-up', async () => {
  const { made } = actions({ 'POST /tasks': { id: 'TL-120' } })
  const { id, followUp } = await made.createTask({ title: 't', siteId: 's', assignee: 'Rahim Uddin', dueDate: '2026-12-20' })
  assert.equal(id, 'TL-120')
  assert.deepEqual(await followUp, [])
})

test('adding a site sends the outline and the single authority as a list', async () => {
  const { made, calls } = actions({ 'POST /sites': { id: 'new-pond' } })
  const id = await made.addSite({ body: { name: ' New Pond ', location: 'Mirpur', ring: [[1, 2], [1, 3], [2, 3]], holes: [] }, type: 'pond', authority: 'DNCC', plannedBudget: 0 })
  assert.equal(id, 'new-pond')
  assert.deepEqual([calls[0].body.name, calls[0].body.authority, calls[0].body.planned_budget], ['New Pond', ['DNCC'], null])
})

test('a report is remembered for "my reports" and returns the server id and token', async () => {
  const { made, remembered } = actions({ 'POST /public/reports': { id: 'RPT-12', tracking_token: 'tok', site_id: 'hatirjheel' } })
  const report = await made.submitReport({ category: 'waste', description: 'd', latitude: 1, longitude: 2, observedAt: '2026-12-01', reporter: {} })
  assert.deepEqual([report.id, report.trackingToken, report.siteId], ['RPT-12', 'tok', 'hatirjheel'])
  assert.equal(remembered.length, 1)
  assert.deepEqual([remembered[0].id, remembered[0].token, remembered[0].category], ['RPT-12', 'tok', 'waste'])
})

test('what the server cannot do yet says so plainly', async () => {
  const { made } = actions()
  await assert.rejects(made.submitCompletion('TL-1', {}), /next release/)
  await assert.rejects(made.saveComparison({}), /satellite/)
})

test('verifying with a task is one request; the new task is the highest id the report now has', async () => {
  const { made, calls, refreshed } = actions({ 'POST /reports/RPT-3/review': { tasks: [{ id: 'TL-101' }, { id: 'TL-118' }, { id: 'TL-109' }] } })
  const created = await made.reviewReport('RPT-3', 'verified', ' ok ', { title: 'Clear', siteId: 'a', assignee: 'Rahim Uddin', dueDate: '2026-12-20', reportId: 'RPT-3' })
  assert.equal(created.id, 'TL-118')
  assert.equal(calls.length, 1)
  assert.equal(calls[0].body.task.assignee_id, 'u-2')
  assert.equal('report_id' in calls[0].body.task, false)
  assert.equal(refreshed(), 1)
})

test('rejecting a report sends no task and returns none', async () => {
  const { made, calls } = actions()
  assert.equal(await made.reviewReport('RPT-3', 'rejected', 'not waste'), null)
  assert.equal(calls[0].body.task, null)
})

test('a draft leaves the report to the server', () => {
  assert.equal('report_id' in draftBody({ title: 't', siteId: 'a', assignee: 'Rahim Uddin', dueDate: '2026-12-20', reportId: 'RPT-1' }, team), false)
})

test('an account change names only what changed', () => {
  assert.deepEqual(accountBody({ canSignIn: false }), { can_sign_in: false })
  assert.deepEqual(accountBody({ role: 'manager', deactivated: false }), { role: 'manager', deactivated: false })
})

test('a new account by invite sends no password, by password sends one', async () => {
  const { made, calls } = actions()
  await made.createAccount({ email: ' a@b.co ', name: 'A B', role: 'coordinator', jobTitle: 'Field Coordinator', delivery: 'invite', password: 'left-over' })
  await made.createAccount({ email: 'c@d.co', name: 'C D', role: 'manager', delivery: 'password', password: 'long-enough-1' })
  assert.equal(calls[0].body.password, null)
  assert.equal(calls[0].body.email, 'a@b.co')
  assert.equal(calls[1].body.password, 'long-enough-1')
  assert.equal(calls[1].body.job_title, null)
})

test('a rejected report stays visible to the person who sent it', () => {
  const own = [{ id: 'RPT-9', token: 't', category: 'waste', description: 'Rubbish by the gate', latitude: 23.7, longitude: 90.4, observedAt: '2026-12-01' }]
  const shaped = publicShape({ sites: [], reports: [], mine: [{ id: 'RPT-9', stage: 'rejected', note: 'Not a waste problem' }], own })
  assert.equal(shaped.communityReports.length, 1)
  assert.deepEqual([shaped.communityReports[0].status, shaped.communityReports[0].stage, shaped.communityReports[0].history[0].note], ['rejected', 'rejected', 'Not a waste problem'])
})

test('the public lakes carry their group as a status, and a report on the list is not doubled', () => {
  const shaped = publicShape({
    sites: [{ id: 'a', public_group: 'attention' }, { id: 'b', public_group: 'stable' }],
    reports: [{ id: 'RPT-1', site_id: 'a', category: 'waste', observed_at: '2026-12-02', stage: 'action_taken', latitude: 1, longitude: 2, photo_ids: ['p1'] }],
    mine: [],
    own: [{ id: 'RPT-1', token: 't', category: 'waste', observedAt: '2026-12-02' }],
  })
  assert.deepEqual(shaped.siteUpdates, { a: { status: 'needs_review' }, b: { status: 'no_change' } })
  assert.equal(shaped.communityReports.length, 1)
  assert.deepEqual([shaped.communityReports[0].status, shaped.communityReports[0].stage, shaped.communityReports[0].photos], ['verified', 'action_taken', [{ id: 'p1' }]])
})

test("a report entered for a resident is a staff request and is not remembered as the manager's own", async () => {
  const { made, calls, remembered } = actions({ 'POST /reports': { id: 'RPT-30' } })
  const id = await made.enterReport({ category: 'waste_dumping', description: 'Rubbish at the gate', latitude: 23.7, longitude: 90.4, observedAt: '2026-12-01', reporter: { name: 'Karim', contact: '017', email: '' } })
  assert.equal(id, 'RPT-30')
  assert.equal(calls[0].path, '/reports')
  assert.equal(calls[0].body.reporter_name, 'Karim')
  assert.equal(remembered.length, 0)
})

test("a resident whose photos cannot be sent yet is told so, not given the server's photo message", async () => {
  const refusal = Object.assign(new Error('Add at least one photo of the problem.'), { code: 'photo_needed' })
  const { made } = actions({ 'POST /public/reports': refusal })
  await assert.rejects(made.submitReport({ category: 'waste', description: 'x', latitude: 1, longitude: 2, observedAt: '2026-12-01', reporter: {} }), /not ready yet/)
})
