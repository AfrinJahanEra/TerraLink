import assert from 'node:assert/strict'
import { fileURLToPath } from 'node:url'
import { after, test } from 'node:test'
import { createServer } from 'vite'

// The module uses the `@/` paths that Vite resolves, so it is loaded through it.
const vite = await createServer({
  configFile: false, logLevel: 'error', appType: 'custom', optimizeDeps: { noDiscovery: true },
  server: { middlewareMode: true, hmr: false, ws: false, watch: null },
  resolve: { alias: { '@': fileURLToPath(new URL('../../../../', import.meta.url)) } },
})
after(() => vite.close())
const { notificationGroups } = await vite.ssrLoadModule('@/features/notifications/utils/notificationGroups')

const scope = (extra = {}) => ({
  tasks: [], expenses: [], communityReports: [],
  sites: [{ id: 'new-pond', name: 'New Pond', status: 'needs_review', measured: null }],
  ...extra,
})

test('the admin has nothing to be told about: every manager item would link to a page the admin cannot open', () => {
  assert.deepEqual(notificationGroups('admin', scope()), [])
})

test('a manager hears about a new lake, and is told it is waiting for its first comparison, not that satellite change was seen', () => {
  const [group] = notificationGroups('manager', scope())
  assert.equal(group.id, 'decide')
  assert.equal(group.items[0].detail, 'New lake: waiting for its first satellite comparison')
  const [measured] = notificationGroups('manager', scope({ sites: [{ id: 'ramna-lake', name: 'Ramna Lake', status: 'needs_review', measured: { result: {} } }] }))
  assert.equal(measured.items[0].detail, 'Satellite change to review')
})
