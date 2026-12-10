import assert from 'node:assert/strict'
import { test } from 'node:test'
import { adminShape, createWorkspaceSync, EMPTY_WORKSPACE, fromServer } from '../workspaceSync.js'

const ok = (data, etag) => ({ status: 200, data, etag })
const same = { status: 304, data: null, etag: null }

function setup(replies) {
  const calls = []
  const seen = []
  const errors = []
  const queue = [...replies]
  const sync = createWorkspaceSync({
    api: {
      request: async (method, path, options) => {
        calls.push({ method, path, headers: options.headers })
        const next = queue.shift()
        const value = typeof next === 'function' ? await next() : next
        if (value instanceof Error) throw value
        return value
      },
    },
    onData: (data) => seen.push(data),
    onError: (error) => errors.push(error),
  })
  return { sync, calls, seen, errors }
}

test('the first load has no etag, the next sends it back', async () => {
  const { sync, calls, seen } = setup([ok({ tasks: [{ id: 'TL-1' }] }, '"a"'), same])
  assert.equal(await sync.refresh(), true)
  assert.equal(await sync.refresh(), false)
  assert.deepEqual(calls.map((c) => c.headers), [{}, { 'If-None-Match': '"a"' }])
  assert.equal(seen.length, 1)
  assert.deepEqual(seen[0].tasks, [{ id: 'TL-1' }])
})

test('a key the server leaves out is filled with an empty one', () => {
  assert.deepEqual(fromServer({ tasks: [{ id: 'x' }] }).customSites, [])
  assert.deepEqual(fromServer({}), EMPTY_WORKSPACE)
})

test('after a change it asks again without the etag', async () => {
  const { sync, calls } = setup([ok({}, '"a"'), ok({}, '"b"')])
  await sync.refresh()
  await sync.refreshNow()
  assert.deepEqual(calls[1].headers, {})
})

test('a failed poll keeps the last copy and reports the error, then clears it', async () => {
  const boom = new Error('offline')
  const { sync, seen, errors } = setup([ok({ tasks: [1] }, '"a"'), boom, same])
  await sync.refresh()
  assert.equal(await sync.refresh(), false)
  await sync.refresh()
  assert.equal(seen.length, 1)
  assert.equal(errors.includes(boom), true)
  assert.equal(errors.at(-1), null)
})

test('an older answer that arrives late does not replace a newer one', async () => {
  let release
  const slow = () => new Promise((resolve) => { release = () => resolve(ok({ tasks: ['old'] }, '"1"')) })
  const { sync, seen } = setup([slow, ok({ tasks: ['new'] }, '"2"')])
  const first = sync.refresh()
  await sync.refresh() // the second request is asked later and answers first
  release()
  await first
  assert.deepEqual(seen.map((s) => s.tasks), [['new']])
})

test('nothing is applied after it is stopped (the person signed out)', async () => {
  let release
  const slow = () => new Promise((resolve) => { release = () => resolve(ok({ tasks: ['secret'] }, '"1"')) })
  const { sync, seen } = setup([slow])
  const pending = sync.refresh()
  sync.stop()
  release()
  await pending
  assert.equal(seen.length, 0)
})

test('the admin reads the team list from /team and gets no programme records', async () => {
  const calls = []
  const seen = []
  const sync = createWorkspaceSync({
    api: { request: async (method, path) => { calls.push(path); return ok([{ id: 'u-1', name: 'Rahim Uddin', initials: 'RU', job_title: 'Field Coordinator', email: 'r@x.co', role: 'coordinator', can_sign_in: true, deactivated: false, has_login: true, open_tasks: 2, availability: 'available', capacity: 4 }], null) } },
    onData: (data) => seen.push(data),
    path: '/team',
    shape: adminShape,
  })
  await sync.refresh()
  assert.deepEqual(calls, ['/team'])
  assert.deepEqual(seen[0].tasks, [])
  assert.deepEqual([seen[0].teamMembers[0].role, seen[0].teamMembers[0].appRole, seen[0].teamMembers[0].canBeAssigned, seen[0].teamMembers[0].openTasks], ['Field Coordinator', 'coordinator', true, 2])
})
