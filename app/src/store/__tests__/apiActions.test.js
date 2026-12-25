import assert from 'node:assert/strict'
import { test } from 'node:test'
import { publicShape } from '../workspaceSync.js'
import { accountBody, createApiActions, serverObservationId, draftBody, expenseBody, expenseResult, inviteStatuses, memberBody, memberIdFor, planBody, queuedInvites, reportBody, taskBody } from '../apiActions.js'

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
    title: 'Clear', description: null, site_id: 'hatirjheel', report_id: 'RPT-001', satellite_detection_id: null, assignee_id: 'u-2',
    due_date: '2026-12-20', priority: 'Medium', estimated_cost: 900, notify_email: true, notify_calendar: true,
  })
})

test('a task made from a satellite finding names the finding, so it cannot be given a second task', () => {
  const body = taskBody({ title: 'Check it', siteId: 'ramna-lake', assignee: 'Rahim Uddin', dueDate: '2026-12-20', satelliteDetectionId: 'det-1' }, team)
  assert.equal(body.satellite_detection_id, 'det-1')
  assert.equal(body.report_id, null)
})

test('a team member keeps the job title under job_title', () => {
  assert.deepEqual(memberBody({ name: 'A B', email: ' a@b.co ', role: 'Field Coordinator', capacity: '3' }), { name: 'A B', email: 'a@b.co', job_title: 'Field Coordinator', capacity: 3 })
  assert.deepEqual(memberBody({ availability: 'on_leave' }), { availability: 'on_leave' })
})

const A = '3f2b8c1e-5d7a-4c9e-9b1a-0a1b2c3d4e5f'
const B = '8d1c2e3f-4a5b-4c6d-8e7f-9a0b1c2d3e4f'

test('a report goes in with its pin and the photos the server already holds', () => {
  const body = reportBody({ category: 'waste', description: ' Rubbish ', latitude: 23.7, longitude: 90.4, observedAt: '2026-12-01', reporter: { name: '', contact: '017', email: '' } })
  assert.deepEqual(body.location, { lat: 23.7, lon: 90.4 })
  assert.deepEqual([body.reporter_name, body.reporter_contact, body.photo_ids], [null, '017', []])
  const withPhotos = reportBody({ category: 'waste', description: 'Rubbish here', latitude: 1, longitude: 2, observedAt: '2026-12-01', reporter: {}, photos: [{ id: A, name: 'a.jpg' }, { id: 'photo-1700-0', name: 'old.jpg' }, { id: B, name: 'b.jpg' }] })
  assert.deepEqual(withPhotos.photo_ids, [A, B]) // only the ids the server made; a local demo id is not one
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

test('editing a site sends only its trimmed name and place', async () => {
  const { made, calls } = actions({ 'PATCH /sites/new-pond': { id: 'new-pond' } })
  await made.updateSite('new-pond', { name: ' New Pond ', location: ' Mirpur ' })
  assert.deepEqual([calls[0].method, calls[0].path, calls[0].body], ['PATCH', '/sites/new-pond', { name: 'New Pond', location: 'Mirpur' }])
})

test('a new report and a join carry the human-check header, a used-up token is not sent twice', async () => {
  const seen = []
  const api = { post: async (path, body, headers) => { seen.push({ path, headers }); return { id: 'RPT-9', tracking_token: 't' } } }
  let tokens = ['one', 'two']
  const made = createApiActions({ api, refresh: async () => {}, teamMembers: team, humanHeaders: () => ({ 'cf-turnstile-response': tokens.shift() }) })
  await made.submitReport({ category: 'waste', description: 'd', latitude: 1, longitude: 2, observedAt: '2026-12-01', reporter: {} })
  await made.joinReport('RPT-1', { target: {}, latitude: 1, longitude: 2, photos: [], reporter: {} })
  assert.deepEqual(seen.map((call) => call.headers), [{ 'cf-turnstile-response': 'one' }, { 'cf-turnstile-response': 'two' }])
})

test('a report is remembered for "my reports" and returns the server id and token', async () => {
  const { made, remembered } = actions({ 'POST /public/reports': { id: 'RPT-12', tracking_token: 'tok', site_id: 'hatirjheel' } })
  const report = await made.submitReport({ category: 'waste', description: 'd', latitude: 1, longitude: 2, observedAt: '2026-12-01', reporter: {} })
  assert.deepEqual([report.id, report.trackingToken, report.siteId], ['RPT-12', 'tok', 'hatirjheel'])
  assert.equal(remembered.length, 1)
  assert.deepEqual([remembered[0].id, remembered[0].token, remembered[0].category], ['RPT-12', 'tok', 'waste'])
})

const observation = (day) => ({ requestedDate: day, acquiredAt: `${day}T04:30:00Z`, windowDays: 15 })
const instantly = { sleep: async () => {}, pollMs: 1, giveUpMs: 5 }

test('saving a measurement asks the server for each image and then saves the pair', async () => {
  const { made, calls, refreshed } = actions({
    'POST /satellite/observations': { status: 'cached', observation: { id: 'obs-1' } },
    'POST /satellite/comparisons': { id: 'CMP-1' },
  })
  await made.saveComparison({ siteId: 'ramna-lake', earlier: observation('2025-02-15'), later: observation('2026-02-15') })
  const asked = calls.filter((call) => call.path === '/satellite/observations')
  assert.deepEqual(asked.map((call) => call.body), [
    { site_id: 'ramna-lake', date: '2025-02-15', window_days: 15 },
    { site_id: 'ramna-lake', date: '2026-02-15', window_days: 15 },
  ])
  assert.deepEqual(calls.at(-1), { method: 'POST', path: '/satellite/comparisons', body: { site_id: 'ramna-lake', earlier_obs_id: 'obs-1', later_obs_id: 'obs-1' } })
  assert.equal(refreshed(), 1) // and the workspace is read again, so the saved measurement shows
})

test('a measurement the server has to make is waited for, and the saved id is the one it made', async () => {
  let polls = 0
  const api = {
    post: async () => ({ status: 'queued', job_id: 7 }),
    get: async (path) => {
      assert.equal(path, '/satellite/jobs/7')
      polls += 1
      return polls < 3 ? { status: 'running' } : { status: 'succeeded', result: { observation_id: 'obs-made' } }
    },
  }
  assert.equal(await serverObservationId(api, 'ramna-lake', observation('2025-02-15'), instantly), 'obs-made')
  assert.equal(polls, 3)
})

test('a measurement that finds no image, fails, or takes too long says so, in words a person can act on', async () => {
  const queued = (job) => ({ post: async () => ({ status: 'queued', job_id: 1 }), get: async () => job })
  await assert.rejects(serverObservationId(queued({ status: 'succeeded', result: { status: 'none' } }), 's', observation('2025-02-15'), instantly), /no usable satellite image near 2025-02-15/)
  await assert.rejects(serverObservationId(queued({ status: 'failed', error: 'Earth Search is down' }), 's', observation('2025-02-15'), instantly), /Earth Search is down/)
  await assert.rejects(serverObservationId(queued({ status: 'running' }), 's', observation('2025-02-15'), instantly), /still measuring/)
  await assert.rejects(serverObservationId({ post: async () => ({}) }, 's', {}, instantly), /no date/)
})

test('a measurement cannot be saved without a water body', async () => {
  const { made } = actions()
  await assert.rejects(made.saveComparison({}), /Choose a water body/)
})

test('proof of work names the uploaded photos and the server does the rest', async () => {
  const { made, calls, refreshed } = actions()
  await made.submitCompletion('TL-7', { photos: [{ id: A, name: 'a.jpg' }], completedOn: '2026-12-02', summary: ' Cleared the bank. ', expensesStatus: 'none', followUp: '', location: { lat: 1, lon: 2 }, aiPrecheck: [{ status: 'done' }] })
  assert.equal(calls[0].path, '/tasks/TL-7/submissions')
  assert.deepEqual(calls[0].body, { summary: 'Cleared the bank.', completed_on: '2026-12-02', follow_up: null, expenses_status: 'none', location: { lat: 1, lon: 2 }, photo_ids: [A] })
  assert.equal(refreshed(), 1)
})

test('an expense carries its receipt photo, and a lake carries its baseline photo', async () => {
  assert.equal(expenseBody({ taskId: 'TL-1', amount: 5, date: '2026-12-01', category: 'labor', description: 'x', receiptPhotos: [{ id: A }] }).receipt_media_id, A)
  assert.equal(expenseBody({ taskId: 'TL-1', amount: 5, date: '2026-12-01', category: 'labor', description: 'x', receiptPhotos: [] }).receipt_media_id, null)
  const { made, calls } = actions({ 'POST /sites': { id: 'new-lake' } })
  await made.addSite({ body: { name: 'New lake', location: 'Dhaka', ring: [[0, 0], [0, 1], [1, 1]] }, baselinePhotoId: A })
  assert.equal(calls[0].body.baseline_media_id, A)
  await made.addSite({ body: { name: 'Other', location: 'Dhaka', ring: [] }, baselinePhotoId: 'baseline-17000' })
  assert.equal(calls[1].body.baseline_media_id, null)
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
  assert.deepEqual(accountBody({ managerId: 'u-1' }), { manager_id: 'u-1' })
  assert.deepEqual(accountBody({ managerId: '' }), { manager_id: null })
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

test('the public list carries what the photo check found, when it found anything', () => {
  const analysis = { hasWaste: true, severity: 'high', photos: [] }
  const shaped = publicShape({
    sites: [], mine: [],
    reports: [
      { id: 'RPT-1', site_id: null, category: 'waste_dumping', observed_at: '2026-12-02', stage: 'verified', latitude: 1, longitude: 2, photo_ids: [A], ai_analysis: analysis },
      { id: 'RPT-2', site_id: null, category: 'waste_dumping', observed_at: '2026-12-02', stage: 'submitted', latitude: 1, longitude: 2, photo_ids: [], ai_analysis: null },
    ],
  })
  assert.deepEqual(shaped.communityReports[0].aiAnalysis, analysis)
  assert.equal('aiAnalysis' in shaped.communityReports[1], false)
})

test('a reminder is asked of the server, which says who it is going to', async () => {
  const { made, calls } = actions({ 'POST /tasks/TL-7/reminder': { queued: true, recipient: 'Rahim Uddin', email: 'rahim@t.test' } })
  const log = await made.emailTaskReminder({ id: 'TL-7' })
  assert.equal(calls[0].path, '/tasks/TL-7/reminder')
  assert.deepEqual([log.status, log.recipient], ['Queued', 'Rahim Uddin · rahim@t.test'])
})

test('invitations are followed per person, and an old failure is not mistaken for the result of sending again', () => {
  const lines = queuedInvites([{ name: 'Rahim', email: 'rahim@t.test' }, { name: '', email: 'partner@t.test' }])
  assert.deepEqual(lines.map((line) => [line.recipient, line.status]), [['Rahim · rahim@t.test', 'Queued'], ['partner@t.test', 'Queued']])
  const first = inviteStatuses(lines, [
    { id: 11, recipient: 'partner@t.test', status: 'Failed', detail: '550 no such mailbox' },
    { id: 10, recipient: 'Rahim · rahim@t.test', status: 'Sent', detail: '' },
    { id: 9, recipient: 'Someone · other-rahim@t.test', status: 'Failed', detail: 'x' },
  ])
  assert.deepEqual(first.map((line) => [line.status, line.rowId]), [['Sent', 10], ['Failed', 11]])
  // Sending again: the line goes back to Queued, and row 11 (the old failure) must not answer for the new attempt.
  const again = first.map((line) => (line.status === 'Failed' ? { ...line, status: 'Queued' } : line))
  assert.equal(inviteStatuses(again, [{ id: 11, recipient: 'partner@t.test', status: 'Failed', detail: '' }])[1].status, 'Queued')
  assert.equal(inviteStatuses(again, [{ id: 12, recipient: 'partner@t.test', status: 'Sent', detail: '' }])[1].status, 'Sent')
})

test('a new report next to an open one says which, so the manager may merge them', () => {
  assert.equal(reportBody({ category: 'waste', photos: [], possibleDuplicateOf: 'RPT-4' }).possible_duplicate_of, 'RPT-4')
  assert.equal(reportBody({ category: 'waste', photos: [] }).possible_duplicate_of, null)
})

test('adding a photo to a report of the same problem follows that report with a token of its own', async () => {
  const { made, calls, remembered } = actions({ 'POST /public/reports/RPT-4/join': { id: 'RPT-4', tracking_token: 'tok-2', site_id: 'gulshan', stage: 'under_review' } })
  const target = { id: 'RPT-4', category: 'waste_dumping', description: 'Bags on the bank', latitude: 23.79, longitude: 90.41, observedAt: '2026-12-10T00:00:00+06:00', siteId: 'gulshan' }
  const report = await made.joinReport('RPT-4', { target, latitude: 23.7901, longitude: 90.4101, photos: [{ id: A }, { id: 'photo-local' }], description: ' Bigger now ', reporter: { name: ' Rina ', contact: '01712345678' } })
  assert.equal(calls[0].path, '/public/reports/RPT-4/join')
  assert.deepEqual(calls[0].body, { location: { lat: 23.7901, lon: 90.4101 }, photo_ids: [A], description: 'Bigger now', reporter_name: 'Rina', reporter_contact: '01712345678', reporter_email: null })
  assert.deepEqual([report.id, report.trackingToken, report.joined], ['RPT-4', 'tok-2', true])
  assert.deepEqual([remembered[0].id, remembered[0].token, remembered[0].category, remembered[0].observedAt], ['RPT-4', 'tok-2', 'waste_dumping', '2026-12-10'])
})

test('a merge names the report it folds into and fetches the workspace again', async () => {
  const { made, calls, refreshed } = actions()
  await made.mergeReport('RPT-7', 'RPT-4')
  assert.deepEqual([calls[0].path, calls[0].body], ['/reports/RPT-7/merge', { into: 'RPT-4' }])
  assert.equal(refreshed(), 1)
})

test('a report merged into another is followed through that one, not shown on its own', () => {
  const own = [{ id: 'RPT-7', token: 't7', category: 'waste', observedAt: '2026-12-01' }]
  const shaped = publicShape({
    sites: [],
    reports: [{ id: 'RPT-4', site_id: null, category: 'waste', observed_at: '2026-12-01', stage: 'verified', latitude: 1, longitude: 2, photo_ids: [] }],
    // The server answers RPT-7's token with the report it was merged into.
    mine: [{ id: 'RPT-4', stage: 'verified', note: null }],
    own,
  })
  assert.deepEqual(shaped.communityReports.map((report) => [report.id, report.yours]), [['RPT-4', true]])
})
