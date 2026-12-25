import assert from 'node:assert/strict'
import { fileURLToPath } from 'node:url'
import { after, test } from 'node:test'
import { createServer } from 'vite'

// siteState uses the `@/` paths that Vite resolves, so it is loaded through it.
const vite = await createServer({
  configFile: false, logLevel: 'error', appType: 'custom', optimizeDeps: { noDiscovery: true },
  server: { middlewareMode: true, hmr: false, ws: false, watch: null },
  resolve: { alias: { '@': fileURLToPath(new URL('../../', import.meta.url)) } },
})
after(() => vite.close())
const { deriveReports, deriveSites, waitingForMeasurement } = await vite.ssrLoadModule('@/domain/siteState')

const workspace = (extra = {}) => ({ tasks: [], expenses: [], communityReports: [], comparisons: [], decisions: {}, siteUpdates: {}, customSites: [], ...extra })

test('a report the server says is resolved stays resolved when the public page has no tasks to check', () => {
  const [report] = deriveReports(workspace({ communityReports: [{ id: 'R-1', siteId: 'ramna-lake', status: 'verified', stage: 'resolved' }] }), [])
  assert.equal(report.resolved, true)
})

test('a report is also resolved when its task was completed as resolved, and not before', () => {
  const reports = workspace({ communityReports: [{ id: 'R-1', siteId: 'ramna-lake', status: 'verified', stage: 'verified' }] })
  const open = { id: 'TL-1', reportId: 'R-1', status: 'open' }
  const done = { id: 'TL-1', reportId: 'R-1', status: 'completed', resolution: { outcome: 'resolved' } }
  assert.equal(deriveReports(reports, [open])[0].resolved, false)
  assert.equal(deriveReports(reports, [done])[0].resolved, true)
})

test('the starting notes that say nothing was measured are recognised, and a real note is not', () => {
  for (const note of ['Sample classification: not yet confirmed by a measured comparison.', 'Queued for a dated satellite comparison and a field visit.', 'Added to the register. Waiting for its first satellite comparison.', '', null]) {
    assert.equal(waitingForMeasurement(note), true, String(note))
  }
  assert.equal(waitingForMeasurement('Field team confirmed the loss on 3 March.'), false)
})

test('a lake does not say it is unmeasured once it has been, whether or not a manager decided', () => {
  const comparison = {
    siteId: 'ramna-lake',
    earlier: { acquiredAt: '2025-01-10T04:30:00Z', waterAreaM2: 90000, agreement: 0.9, cloudCover: 1, validPercent: 100, quality: 'suitable' },
    later: { acquiredAt: '2026-01-12T04:30:00Z', waterAreaM2: 89000, agreement: 0.9, cloudCover: 1, validPercent: 100, quality: 'suitable' },
    result: { verdict: 'within_uncertainty', warnings: [], deltaM2: -1000, percent: -1.1, uncertaintyM2: 2000, seasonGapDays: 2, reliable: true },
  }
  const ramna = (sites) => sites.find((site) => site.id === 'ramna-lake')
  const decided = { 'ramna-lake': { status: 'inconclusive', note: 'Waiting for a visit', by: 'Nusrat', at: '2026-02-01T00:00:00Z' } }
  // Deciding writes the decision and the lake's status, as the app's decide action does.
  const siteUpdates = { 'ramna-lake': { status: 'inconclusive' } }
  const before = ramna(deriveSites(workspace({ decisions: decided, siteUpdates }), []))
  const afterMeasuring = ramna(deriveSites(workspace({ decisions: decided, siteUpdates, comparisons: [comparison] }), []))
  assert.match(before.reviewNote, /not yet confirmed|Sample classification/i)
  assert.doesNotMatch(afterMeasuring.reviewNote, /not yet confirmed|Sample classification/i)
  assert.equal(afterMeasuring.status, 'inconclusive') // the manager's decision still wins
})
