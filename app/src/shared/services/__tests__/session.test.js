import assert from 'node:assert/strict'
import { test } from 'node:test'
import { createSession } from '../session.js'

const memory = () => {
  const data = new Map()
  return { getItem: (k) => data.get(k) ?? null, setItem: (k, v) => data.set(k, v), removeItem: (k) => data.delete(k) }
}
const reply = (status, body) => ({ status, ok: status >= 200 && status < 300, json: async () => body })

function make(responses, { storage = memory(), now = () => 1_000_000 } = {}) {
  const calls = []
  const queue = [...responses]
  const session = createSession({
    supabaseUrl: 'http://auth.test/',
    anonKey: 'anon',
    storage,
    now,
    fetchImpl: async (url, init) => {
      calls.push({ url, init })
      const next = queue.shift()
      if (next instanceof Error) throw next
      return next
    },
  })
  return { session, calls, storage }
}

const token = { access_token: 'a1', refresh_token: 'r1', expires_in: 3600 }

test('signing in stores the session and sends the anon key', async () => {
  const { session, calls, storage } = make([reply(200, token)])
  await session.signIn('a@b.co', 'secret')
  assert.equal(session.accessToken(), 'a1')
  assert.equal(calls[0].url, 'http://auth.test/auth/v1/token?grant_type=password')
  assert.equal(calls[0].init.headers.apikey, 'anon')
  assert.deepEqual(JSON.parse(calls[0].init.body), { email: 'a@b.co', password: 'secret' })
  assert.ok(storage.getItem('terralink.session'))
})

test('a reload keeps the person signed in', async () => {
  const first = make([reply(200, token)])
  await first.session.signIn('a@b.co', 'secret')
  const second = make([], { storage: first.storage })
  assert.equal(second.session.isSignedIn(), true)
  assert.equal(second.session.accessToken(), 'a1')
})

test('wrong credentials give one plain message', async () => {
  const { session } = make([reply(400, { error_code: 'invalid_credentials' })])
  await assert.rejects(session.signIn('a@b.co', 'nope'), /do not match/)
  assert.equal(session.isSignedIn(), false)
})

test('an unreachable sign-in service is not reported as wrong credentials', async () => {
  const { session } = make([new TypeError('Failed to fetch')])
  await assert.rejects(session.signIn('a@b.co', 'x'), /could not be reached/)
})

test('refreshing swaps the tokens, and two callers share one request', async () => {
  const { session, calls } = make([reply(200, token), reply(200, { access_token: 'a2', refresh_token: 'r2', expires_in: 3600 })])
  await session.signIn('a@b.co', 'secret')
  const results = await Promise.all([session.refresh(), session.refresh()])
  assert.deepEqual(results, [true, true])
  assert.equal(calls.length, 2)
  assert.equal(JSON.parse(calls[1].init.body).refresh_token, 'r1')
  assert.equal(session.accessToken(), 'a2')
})

test('a refused refresh token ends the session, a server error does not', async () => {
  const refused = make([reply(200, token), reply(400, {})])
  await refused.session.signIn('a@b.co', 'secret')
  assert.equal(await refused.session.refresh(), false)
  assert.equal(refused.session.isSignedIn(), false)

  const flaky = make([reply(200, token), reply(503, {})])
  await flaky.session.signIn('a@b.co', 'secret')
  assert.equal(await flaky.session.refresh(), false)
  assert.equal(flaky.session.isSignedIn(), true)
})

test('signing out forgets the session first, then tells the server', async () => {
  const { session, calls, storage } = make([reply(200, token), reply(204, {})])
  await session.signIn('a@b.co', 'secret')
  const seen = []
  session.subscribe((s) => seen.push(s))
  await session.signOut()
  assert.equal(storage.getItem('terralink.session'), null)
  assert.deepEqual(seen, [null])
  assert.equal(calls[1].init.headers.Authorization, 'Bearer a1')
})

test('signing out still works when the server cannot be reached', async () => {
  const { session } = make([reply(200, token), new TypeError('offline')])
  await session.signIn('a@b.co', 'secret')
  await session.signOut()
  assert.equal(session.isSignedIn(), false)
})

test('it knows when the token is about to expire', async () => {
  let clock = 1_000_000
  const { session } = make([reply(200, { ...token, expires_in: 100 })], { now: () => clock })
  await session.signIn('a@b.co', 'secret')
  assert.equal(session.expiresSoon(), false)
  clock += 80_000
  assert.equal(session.expiresSoon(), true)
})
