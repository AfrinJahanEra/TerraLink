import assert from 'node:assert/strict'
import { test } from 'node:test'
import { createSession, parseAuthFragment } from '../session.js'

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

test('an invite link carries the tokens in the fragment', () => {
  assert.deepEqual(parseAuthFragment('#access_token=a&refresh_token=r&expires_in=600&token_type=bearer&type=invite'), {
    access_token: 'a', refresh_token: 'r', expires_in: 600, type: 'invite',
  })
})

test('a fragment that is not an auth link is ignored', () => {
  assert.equal(parseAuthFragment(''), null)
  assert.equal(parseAuthFragment('#section-2'), null)
  assert.equal(parseAuthFragment('#access_token=a&refresh_token=r&type=unknown'), null)
  assert.equal(parseAuthFragment('#access_token=a&type=invite'), null)
})

test('a failed link says it expired, in plain words', () => {
  assert.match(parseAuthFragment('#error=access_denied&error_code=otp_expired&error_description=Email+link+is+invalid').error, /expired/)
  assert.match(parseAuthFragment('#error=server_error').error, /did not work/)
})

test('choosing a password after an invite signs in with the link tokens and saves the password', async () => {
  const { session, calls } = make([reply(200, {})])
  session.adopt({ access_token: 'inv', refresh_token: 'rt', expires_in: 3600 })
  assert.equal(session.accessToken(), 'inv')
  await session.setPassword('a-good-password')
  assert.equal(calls[0].url, 'http://auth.test/auth/v1/user')
  assert.equal(calls[0].init.method, 'PUT')
  assert.equal(calls[0].init.headers.Authorization, 'Bearer inv')
  assert.deepEqual(JSON.parse(calls[0].init.body), { password: 'a-good-password' })
})

test('a password cannot be set without a link session, and a weak one is explained', async () => {
  const bare = make([])
  await assert.rejects(bare.session.setPassword('x'), /expired/)
  const weak = make([reply(422, { error_code: 'weak_password' })])
  weak.session.adopt({ access_token: 'inv', refresh_token: 'rt' })
  await assert.rejects(weak.session.setPassword('password'), /longer/)
})

test('a tab that slept takes the session another tab renewed instead of spending its old token', async () => {
  const storage = memory()
  const first = make([reply(200, token)], { storage })
  await first.session.signIn('a@b.co', 'secret') // this tab holds r1
  // Another tab renewed the session meanwhile: the shared storage now holds r2.
  storage.setItem('terralink.session', JSON.stringify({ access_token: 'a2', refresh_token: 'r2', expires_at: 9_999_999_999 }))
  assert.equal(await first.session.refresh(), true)
  assert.equal(first.session.accessToken(), 'a2')
  assert.equal(first.calls.length, 1) // only the sign-in: no refresh request was made with the old token
})

test('a refused old token does not end a session another tab already renewed', async () => {
  const storage = memory()
  const slow = make([reply(200, token), reply(400, {})], { storage })
  await slow.session.signIn('a@b.co', 'secret')
  const refreshing = slow.session.refresh() // asks with r1 ...
  storage.setItem('terralink.session', JSON.stringify({ access_token: 'a2', refresh_token: 'r2', expires_at: 9_999_999_999 })) // ... while another tab stores r2
  assert.equal(await refreshing, true)
  assert.equal(slow.session.isSignedIn(), true)
  assert.equal(slow.session.accessToken(), 'a2')
})

test('a busy sign-in service (429) does not end the session either', async () => {
  const busy = make([reply(200, token), reply(429, {})])
  await busy.session.signIn('a@b.co', 'secret')
  assert.equal(await busy.session.refresh(), false)
  assert.equal(busy.session.isSignedIn(), true)
})

test('another tab signing out signs this one out', async () => {
  const storage = memory()
  const tab = make([reply(200, token)], { storage })
  await tab.session.signIn('a@b.co', 'secret')
  const seen = []
  tab.session.subscribe((next) => seen.push(next))
  storage.removeItem('terralink.session')
  assert.equal(tab.session.reload(), true)
  assert.equal(tab.session.isSignedIn(), false)
  assert.deepEqual(seen, [null])
  assert.equal(tab.session.reload(), false) // nothing more changed
})

test('asking for a password reset always looks the same, and says when it could not be reached', async () => {
  const known = make([reply(200, {})])
  await known.session.recover('a@b.co', 'https://app.test/set-password')
  assert.equal(known.calls[0].url, 'http://auth.test/auth/v1/recover')
  assert.deepEqual(JSON.parse(known.calls[0].init.body), { email: 'a@b.co', redirect_to: 'https://app.test/set-password' })
  const unknown = make([reply(404, {})]) // an unknown email must not give a different answer
  await unknown.session.recover('nobody@b.co')
  await assert.rejects(make([new Error('offline')]).session.recover('a@b.co'), /Could not be reached/)
})
