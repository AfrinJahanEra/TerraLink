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
const { buildSiteSummary, wasteReportsFor } = await vite.ssrLoadModule('@/features/compare/utils/siteSummary')
const { deriveSites } = await vite.ssrLoadModule('@/domain/siteState')

const image = (acquiredAt, waterAreaM2, agreement = 0.9) => ({ acquiredAt, waterAreaM2, agreement, cloudCover: 1, validPercent: 100, quality: 'suitable' })
const earlier = image('2025-01-10T04:30:00Z', 90000)
const later = image('2026-01-12T04:30:00Z', 30000)
const result = (verdict, warnings = []) => ({ verdict, warnings, deltaM2: -60000, percent: -66.7, uncertaintyM2: 2000, seasonGapDays: 2, reliable: verdict !== 'not_reliable' })
const wasteReport = {
  id: 'RPT-9', observedAt: '2026-01-11', status: 'verified',
  aiAnalysis: { regions: 1, types: ['Mixed solid waste'], severity: 'high', confidence: 0.9, recommendation: 'Send a cleanup crew.' },
}

test('a measurement that is not reliable is never summed up as good news', () => {
  const summary = buildSiteSummary({ earlier, later, result: result('not_reliable', ['The layers disagree.']) })
  assert.equal(summary.headline, 'Water change could not be measured')
  assert.equal(summary.tone, 'warn')
  assert.doesNotMatch(JSON.stringify(summary), /No sign of a problem|shows no loss|Image quality: use with care/)
  assert.equal(summary.points[1].title, 'Image quality: not good enough to compare')
  assert.match(summary.nextStep, /other dates/)
})

test('waste with an unreliable measurement does not claim that no water was lost', () => {
  const summary = buildSiteSummary({ earlier, later, result: result('not_reliable'), wasteReport })
  assert.equal(summary.headline, 'Waste dumping, water change unknown')
  assert.doesNotMatch(summary.conclusion, /no loss/)
  assert.equal(summary.nextStep, 'Send a cleanup crew.')
})

test('reliable measurements keep their conclusions', () => {
  assert.equal(buildSiteSummary({ earlier, later, result: result('decrease') }).headline, 'Water loss, no ground evidence yet')
  assert.equal(buildSiteSummary({ earlier, later, result: result('within_uncertainty') }).tone, 'ok')
})

test('a saved loss that rests on disagreeing layers no longer flags the lake', () => {
  const site = (agreement) => deriveSites({
    siteUpdates: {}, decisions: {}, customSites: [],
    comparisons: [{ id: 'CMP-001', siteId: 'dhanmondi-lake', earlier, later: { ...later, agreement }, result: result('decrease') }],
  }, []).find((item) => item.id === 'dhanmondi-lake')
  assert.equal(site(0.9).status, 'needs_review')
  assert.notEqual(site(0.2).status, 'needs_review')
  assert.equal(site(0.2).measured.result.verdict, 'not_reliable')
})

test('only reports that are still open count as waste on the ground at a lake', () => {
  const found = (id, extra = {}) => ({ id, siteId: 'hatirjheel', createdAt: `2026-01-1${id}`, status: 'verified', aiAnalysis: { hasWaste: true }, ...extra })
  const reports = [
    found('1'),
    found('2', { status: 'pending' }),
    found('3', { status: 'rejected' }), // rejected, or a duplicate merged into another report
    found('4', { resolved: true }), // fixed already
    found('5', { siteId: 'ramna-lake' }),
    found('6', { aiAnalysis: { hasWaste: false } }),
  ]
  assert.deepEqual(wasteReportsFor(reports, 'hatirjheel').map((report) => report.id), ['2', '1'])
})

test('a loss on a lake where the water layers only partly agree is a sign to look, not a measured figure', () => {
  const partly = (agreement) => buildSiteSummary({ earlier: { ...earlier, agreement }, later: { ...later, agreement: 0.9 }, result: result('decrease') })
  const text = (summary) => summary.points.map((point) => point.text).join(' ')
  assert.match(text(partly(0.55)), /agree on only 55% of the water/)
  assert.match(text(partly(0.55)), /not as a measured figure/)
  assert.doesNotMatch(text(partly(0.55)), /the loss is real/)
  // When they agree well, it says what it always said.
  assert.match(text(partly(0.9)), /the loss is real at satellite scale/)
  // An image whose agreement was not recorded is not accused of anything.
  assert.match(text(partly(undefined)), /the loss is real at satellite scale/)
})
