import assert from 'node:assert/strict'
import { test } from 'node:test'
import { createEmailService } from '../emailDelivery.js'
import { describeEmailResult, describeTaskFollowUp } from '../../../features/notifications/communications.js'
import { createEmailHandler } from '../../../../../server/node/src/email/emailService.js'
import emailEndpoint from '../../../../api/email.js'
import emailStatusEndpoint from '../../../../api/email/status.js'
import { overLimit, resetLimits } from '../../../../api/_access.js'

const jsonReply = (status, body) => ({
  status,
  ok: status >= 200 && status < 300,
  headers: { get: (name) => (name.toLowerCase() === 'content-type' ? 'application/json' : null) },
  json: async () => body,
})

function mockRes() {
  const res = {
    statusCode: 200,
    headers: {},
    body: null,
    setHeader(name, value) {
      this.headers[name] = value
    },
    status(code) {
      this.statusCode = code
      return this
    },
    json(payload) {
      this.body = payload
      return this
    },
  }
  return res
}

test('demo mode simulates emails without calling /api/email or EmailJS', async () => {
  let fetchCalls = 0
  let emailjsCalls = 0
  const service = createEmailService({
    apiMode: false,
    env: {
      VITE_EMAILJS_PUBLIC_KEY: 'pub-key',
      VITE_EMAILJS_SERVICE_ID: 'svc-id',
      VITE_EMAILJS_TEMPLATE_ID: 'tpl-id',
    },
    fetchImpl: async () => {
      fetchCalls += 1
      return jsonReply(200, { configured: true, from: 'live@gmail.com', missing: [] })
    },
    emailjsSend: async () => {
      emailjsCalls += 1
      return { status: 200 }
    },
  })

  const setup = await service.resolveEmailSetup()
  assert.deepEqual(setup, { configured: true, mode: 'demo', from: 'demo@terralink.demo', missing: [] })
  assert.equal(fetchCalls, 0)

  const result = await service.sendEmailNotification({
    type: 'task_assign',
    toName: 'Someone',
    toEmail: 'realperson@gmail.com',
    subject: 'Task assigned',
    message: 'Details',
  })
  assert.equal(result.simulated, true)
  assert.equal(result.mode, 'demo')
  assert.equal(fetchCalls, 0)
  assert.equal(emailjsCalls, 0)
})

test('even with live email enabled, reserved/demo recipients are simulated without outbound requests', async () => {
  let fetchCalls = 0
  let emailjsCalls = 0
  const service = createEmailService({
    apiMode: true,
    env: {
      VITE_EMAILJS_PUBLIC_KEY: 'pub-key',
      VITE_EMAILJS_SERVICE_ID: 'svc-id',
      VITE_EMAILJS_TEMPLATE_ID: 'tpl-id',
    },
    fetchImpl: async () => {
      fetchCalls += 1
      return jsonReply(200, { configured: true, from: 'ops@terralink.org', missing: [] })
    },
    emailjsSend: async () => {
      emailjsCalls += 1
      return { status: 200 }
    },
  })

  const result = await service.sendEmailNotification({
    type: 'task_assign',
    toName: 'Rahim Uddin',
    toEmail: 'coordinator@terralink.demo',
    subject: 'Task assigned',
    message: 'Details',
  })
  assert.equal(result.simulated, true)
  assert.equal(fetchCalls, 0)
  assert.equal(emailjsCalls, 0)
})

test('live mode sends real recipient mail via SMTP when configured, or EmailJS fallback otherwise', async () => {
  const smtpRequests = []
  const smtpService = createEmailService({
    apiMode: true,
    fetchImpl: async (url, init) => {
      smtpRequests.push({ url, init })
      if (url === '/api/email/status') return jsonReply(200, { configured: true, from: 'ops@terralink.org', missing: [] })
      return jsonReply(200, { messageId: 'msg-1', accepted: ['staff@terralink.org'] })
    },
    emailjsSend: async () => {
      throw new Error('EmailJS should not be called when SMTP is configured')
    },
  })

  const smtpResult = await smtpService.sendEmailNotification({
    type: 'task_assign',
    toName: 'Staff',
    toEmail: 'staff@terralink.org',
    subject: 'Hello',
    message: 'Body',
  })
  assert.equal(smtpResult.messageId, 'msg-1')
  assert.deepEqual(smtpRequests.map((r) => r.url), ['/api/email/status', '/api/email'])

  const emailjsCalls = []
  const fallbackService = createEmailService({
    apiMode: true,
    env: {
      VITE_EMAILJS_PUBLIC_KEY: 'pub-key',
      VITE_EMAILJS_SERVICE_ID: 'svc-id',
      VITE_EMAILJS_TEMPLATE_ID: 'tpl-default',
    },
    fetchImpl: async () => jsonReply(200, { configured: false, from: '', missing: ['SMTP_USER', 'SMTP_PASS'] }),
    emailjsSend: async (...args) => {
      emailjsCalls.push(args)
      return { status: 200 }
    },
  })

  await fallbackService.sendEmailNotification({
    type: 'task_assign',
    toName: 'Staff',
    toEmail: 'staff@terralink.org',
    subject: 'Fallback',
    message: 'Body',
  })
  assert.equal(emailjsCalls.length, 1)
  assert.equal(emailjsCalls[0][2].to_email, 'staff@terralink.org')
})

test('server SMTP handler simulates demo recipients and honors DISABLE_LIVE_EMAIL', async () => {
  let sentCount = 0
  const fakeNodemailer = {
    createTransport: () => ({
      sendMail: async () => {
        sentCount += 1
        return { messageId: 'real-1', accepted: ['a@b.org'] }
      },
    }),
  }

  const handler = createEmailHandler({ SMTP_USER: 'ops@terralink.org', SMTP_PASS: 'secret' }, fakeNodemailer)
  const simulated = await handler.send({ to: 'coordinator@terralink.demo', subject: 'Test', text: 'Hi' })
  assert.equal(simulated.simulated, true)
  assert.equal(sentCount, 0)

  const disabled = createEmailHandler({ DISABLE_LIVE_EMAIL: 'true', SMTP_USER: 'ops@terralink.org', SMTP_PASS: 'secret' }, fakeNodemailer)
  assert.equal(disabled.status().configured, false)
  assert.equal(disabled.status().demoMode, true)
  await assert.rejects(
    disabled.send({ to: 'real@gmail.com', subject: 'Test', text: 'Hi' }),
    /disabled in demo mode/i,
  )
  assert.equal(sentCount, 0)
})

test('public Vercel /api/email endpoints refuse live delivery unless ALLOW_PUBLIC_DEMO_EMAIL=true', async () => {
  const prev = process.env.ALLOW_PUBLIC_DEMO_EMAIL
  delete process.env.ALLOW_PUBLIC_DEMO_EMAIL
  try {
    const statusRes = mockRes()
    await emailStatusEndpoint({ method: 'GET', headers: {} }, statusRes)
    assert.equal(statusRes.statusCode, 200)
    assert.deepEqual(statusRes.body, { configured: false, demoMode: true, from: '', missing: [] })

    const sendRes = mockRes()
    await emailEndpoint({ method: 'POST', body: { to: 'real@gmail.com', subject: 'Hi', text: 'Test' } }, sendRes)
    assert.equal(sendRes.statusCode, 403)
    assert.match(sendRes.body.error, /disabled in public demo mode/i)
  } finally {
    if (prev !== undefined) process.env.ALLOW_PUBLIC_DEMO_EMAIL = prev
  }
})

test('switched on, the public endpoint still writes only to the listed recipients', async () => {
  const names = ['ALLOW_PUBLIC_DEMO_EMAIL', 'DEMO_EMAIL_RECIPIENTS', 'SMTP_USER', 'SMTP_PASS']
  const saved = Object.fromEntries(names.map((name) => [name, process.env[name]]))
  const post = async (to) => {
    const res = mockRes()
    await emailEndpoint({ method: 'POST', body: { to, subject: 'Hi', text: 'Test' } }, res)
    return res.statusCode
  }
  try {
    names.forEach((name) => { delete process.env[name] })
    process.env.ALLOW_PUBLIC_DEMO_EMAIL = 'true'
    assert.equal(await post('team@ngo.org'), 403)
    process.env.DEMO_EMAIL_RECIPIENTS = 'team@ngo.org, @lakes.org'
    assert.equal(await post('stranger@gmail.com'), 403)
    assert.equal(await post('x@evil-lakes.org'), 403)
    assert.equal(await post('stranger@gmail.com,x@lakes.org'), 403)
    // Allowed recipients get past the check and stop only because this test has no SMTP account.
    assert.equal(await post('team@ngo.org'), 502)
    assert.equal(await post('anyone@lakes.org'), 502)
  } finally {
    names.forEach((name) => { if (saved[name] === undefined) delete process.env[name]; else process.env[name] = saved[name] })
  }
})

test('communication notices describe simulated demo emails clearly', () => {
  const log = { channel: 'Email', status: 'Simulated', recipient: 'Rahim Uddin · coordinator@terralink.demo' }
  assert.match(describeEmailResult([log], 'reminder'), /Demo mode: 1 reminder simulated/i)
  assert.match(describeTaskFollowUp('TL-109', [log]), /Email simulated in demo mode \(no real email sent to Rahim Uddin\)/)
})

// --- with a TerraLink server connected, only a signed-in manager may send -----------------------------------------------------

async function withServer(me, run) {
  const saved = { fetch: globalThis.fetch, API_URL: process.env.API_URL, ALLOW: process.env.ALLOW_PUBLIC_DEMO_EMAIL }
  process.env.API_URL = 'https://api.terralink.test/api/v1'
  delete process.env.ALLOW_PUBLIC_DEMO_EMAIL
  const asked = []
  globalThis.fetch = async (url, init) => {
    asked.push({ url, authorization: init?.headers?.Authorization })
    if (me instanceof Error) throw me
    return me === null ? { ok: false, status: 401, json: async () => ({}) } : { ok: true, status: 200, json: async () => me }
  }
  resetLimits()
  try {
    await run(asked)
  } finally {
    globalThis.fetch = saved.fetch
    if (saved.API_URL === undefined) delete process.env.API_URL
    else process.env.API_URL = saved.API_URL
    if (saved.ALLOW !== undefined) process.env.ALLOW_PUBLIC_DEMO_EMAIL = saved.ALLOW
  }
}

const post = async (headers) => {
  const res = mockRes()
  await emailEndpoint({ method: 'POST', headers, body: { to: 'anyone@ngo.org', subject: 'Hi', text: 'Report' } }, res)
  return res
}

test('with a server connected, a request with no sign-in is refused, and the server is asked about a token it is given', async () => {
  await withServer({ id: 'm-1', role: 'manager' }, async (asked) => {
    assert.equal((await post({})).statusCode, 401)
    assert.equal(asked.length, 0) // no token: nothing to check
    const answered = await post({ authorization: 'Bearer abc' })
    assert.notEqual(answered.statusCode, 401) // a manager got as far as sending (no mail server is set up in a test, so it then fails)
    assert.notEqual(answered.statusCode, 403)
    assert.deepEqual(asked.map((item) => [item.url, item.authorization]), [['https://api.terralink.test/api/v1/me', 'Bearer abc']])
  })
})

test('with a server connected, a coordinator, an invalid token and an unreachable server are each refused plainly', async () => {
  await withServer({ id: 'c-1', role: 'coordinator' }, async () => {
    const res = await post({ authorization: 'Bearer abc' })
    assert.equal(res.statusCode, 403)
    assert.match(res.body.error, /project manager/i)
  })
  await withServer(null, async () => assert.equal((await post({ authorization: 'Bearer stale' })).statusCode, 401))
  await withServer(new Error('offline'), async () => assert.equal((await post({ authorization: 'Bearer abc' })).statusCode, 503))
})

test('with a server connected, the sender address is told only to a signed-in manager', async () => {
  await withServer({ id: 'm-1', role: 'manager' }, async () => {
    const anonymous = mockRes()
    await emailStatusEndpoint({ method: 'GET', headers: {} }, anonymous)
    assert.deepEqual(anonymous.body, { configured: false, demoMode: false, from: '', missing: [] })
    const manager = mockRes()
    await emailStatusEndpoint({ method: 'GET', headers: { authorization: 'Bearer abc' } }, manager)
    assert.equal(typeof manager.body.configured, 'boolean')
  })
})

test('one person can send 20 emails a minute, then waits', () => {
  resetLimits()
  const start = 1_000_000
  for (let sent = 0; sent < 20; sent += 1) assert.equal(overLimit('member:m-1', start + sent), false)
  assert.equal(overLimit('member:m-1', start + 30), true)
  assert.equal(overLimit('member:m-2', start + 30), false) // someone else is not affected
  assert.equal(overLimit('member:m-1', start + 61_000), false) // a minute later it is allowed again
})
