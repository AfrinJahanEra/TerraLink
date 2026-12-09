import assert from 'node:assert/strict'
import { test } from 'node:test'
import { ApiError, createApiClient } from '../apiClient.js'

const reply = (status, body, headers = {}) => ({
  status,
  ok: status >= 200 && status < 300,
  headers: { get: (name) => headers[name] ?? null },
  text: async () => (body === undefined ? '' : JSON.stringify(body)),
})

function client(responses, extra = {}) {
  const calls = []
  const queue = [...responses]
  const api = createApiClient({
    baseUrl: 'http://api.test/api/v1/',
    getToken: () => ('token' in extra ? extra.token : 'tok-1'),
    fetchImpl: async (url, init) => {
      calls.push({ url, init })
      const next = queue.shift()
      if (next instanceof Error) throw next
      return next
    },
    ...extra.options,
  })
  return { api, calls }
}

test('sends the token and JSON, and returns the parsed body', async () => {
  const { api, calls } = client([reply(201, { id: 'TL-1' })])
  assert.deepEqual(await api.post('/tasks', { title: 'x' }), { id: 'TL-1' })
  assert.equal(calls[0].url, 'http://api.test/api/v1/tasks')
  assert.equal(calls[0].init.headers.Authorization, 'Bearer tok-1')
  assert.equal(calls[0].init.headers['Content-Type'], 'application/json')
  assert.equal(calls[0].init.body, '{"title":"x"}')
})

test('sends no body header on a GET and no token when signed out', async () => {
  const { api, calls } = client([reply(200, [])], { token: null })
  await api.get('/tasks')
  assert.equal(calls[0].init.headers.Authorization, undefined)
  assert.equal(calls[0].init.headers['Content-Type'], undefined)
})

test("an error carries the server's message, code and status", async () => {
  const { api } = client([reply(409, { error: { code: 'task_closed', message: 'This task is cancelled.', details: { a: 1 } } })])
  await assert.rejects(api.post('/tasks/TL-1/budget', { amount: 5 }), (error) => {
    assert.ok(error instanceof ApiError)
    assert.deepEqual([error.message, error.code, error.status, error.details], ['This task is cancelled.', 'task_closed', 409, { a: 1 }])
    return true
  })
})

test('a failure with no JSON body still gives a readable error', async () => {
  const { api } = client([reply(502)])
  await assert.rejects(api.get('/tasks'), (error) => error.status === 502 && error.message === 'The request failed.')
})

test('an unreachable server gives one friendly message', async () => {
  const { api } = client([new TypeError('Failed to fetch')])
  await assert.rejects(api.get('/tasks'), (error) => error.code === 'network' && /could not be reached/.test(error.message))
})

test('an expired session is refreshed once and the request is retried', async () => {
  let token = 'old'
  const { api, calls } = client([reply(401, { error: { message: 'expired' } }), reply(200, { ok: true })], {
    options: {
      getToken: () => token,
      refresh: async () => {
        token = 'new'
        return true
      },
    },
  })
  assert.deepEqual(await api.get('/me'), { ok: true })
  assert.deepEqual(calls.map((c) => c.init.headers.Authorization), ['Bearer old', 'Bearer new'])
})

test('a 401 that cannot be refreshed signs the person out', async () => {
  let signedOut = 0
  const { api, calls } = client([reply(401, { error: { code: 'unauthorized', message: 'Sign in again.' } })], {
    options: { refresh: async () => false, onSignedOut: () => { signedOut += 1 } },
  })
  await assert.rejects(api.get('/me'), (error) => error.status === 401)
  assert.equal(calls.length, 1)
  assert.equal(signedOut, 1)
})

test('a 403 does not sign anyone out (the team gate speaks for itself)', async () => {
  let signedOut = 0
  const { api } = client([reply(403, { error: { code: 'not_on_team', message: 'Your email is not on the TerraLink team.' } })], {
    options: { onSignedOut: () => { signedOut += 1 } },
  })
  await assert.rejects(api.get('/me'), (error) => error.code === 'not_on_team')
  assert.equal(signedOut, 0)
})

test('a 304 answers without data and keeps the etag', async () => {
  const { api, calls } = client([reply(304, undefined, { ETag: '"abc"' })])
  const result = await api.request('GET', '/workspace', { headers: { 'If-None-Match': '"abc"' } })
  assert.deepEqual(result, { status: 304, data: null, etag: '"abc"' })
  assert.equal(calls[0].init.headers['If-None-Match'], '"abc"')
})
