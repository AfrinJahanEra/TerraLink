import assert from 'node:assert/strict'
import { fileURLToPath } from 'node:url'
import { after, test } from 'node:test'
import { createServer } from 'vite'

// These modules use the `@/` paths that Vite resolves, so they are loaded through it.
const vite = await createServer({
  configFile: false, logLevel: 'error', appType: 'custom', optimizeDeps: { noDiscovery: true },
  server: { middlewareMode: true, hmr: false, ws: false, watch: null },
  resolve: { alias: { '@': fileURLToPath(new URL('../../../../', import.meta.url)) } },
})
after(() => vite.close())
const { buildReportData, taskInPeriod } = await vite.ssrLoadModule('@/features/progress-report/utils/reportData')

const site = { id: 'hatirjheel', name: 'Hatirjheel Lake', location: 'Dhaka', status: 'needs_review' }
const task = (id, extra = {}) => ({ id, siteId: 'hatirjheel', title: id, status: 'open', dueDate: '2026-12-20', actualCost: 0, estimatedCost: 1000, ...extra })
const period = { from: '2026-12-01', to: '2026-12-25' }
const build = (tasks, extra = {}) => buildReportData({ sites: [site], tasks, decisions: {}, expenses: [], siteBudgets: {}, siteId: 'all', ...period, ...extra })

test('a task belongs to a period when it was due in it or finished in it', () => {
  assert.equal(taskInPeriod(task('due', { dueDate: '2026-12-10' }), period.from, period.to), true)
  // Approved on the 25th, due the following week: it was finished in the period, so it counts.
  assert.equal(taskInPeriod(task('done', { dueDate: '2027-01-02', status: 'completed', completedAt: '2026-12-25T10:00:00Z' }), period.from, period.to), true)
  assert.equal(taskInPeriod(task('done-by-resolution', { dueDate: '2027-01-02', status: 'completed', resolution: { outcome: 'resolved', at: '2026-12-24T09:00:00Z' } }), period.from, period.to), true)
  assert.equal(taskInPeriod(task('later', { dueDate: '2027-01-02' }), period.from, period.to), false)
  assert.equal(taskInPeriod(task('earlier', { dueDate: '2026-11-20', status: 'completed', completedAt: '2026-11-21T10:00:00Z' }), period.from, period.to), false)
})

test('the report counts the work approved on its last day even though its deadline is next week', () => {
  const report = build([
    task('TL-1', { dueDate: '2027-01-02', status: 'completed', completedAt: '2026-12-25T10:00:00Z' }),
    task('TL-2', { dueDate: '2027-01-03', status: 'completed', completedAt: '2026-12-25T11:00:00Z' }),
    task('TL-3', { dueDate: '2027-02-01' }),
  ])
  assert.deepEqual(report.tasks.map((item) => item.id), ['TL-1', 'TL-2'])
  assert.match(String(report.tasks.filter((item) => item.status === 'completed').length), /^2$/)
})

test('the report says it is sample data only when it is', () => {
  assert.equal(build([]).sample, true) // the demonstration, as before
  assert.equal(build([], { sample: false }).sample, false) // a real workspace
})
