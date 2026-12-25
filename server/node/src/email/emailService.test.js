import assert from 'node:assert/strict'
import { Buffer } from 'node:buffer'
import fs from 'node:fs'
import os from 'node:os'
import path from 'node:path'
import { after, test } from 'node:test'
import nodemailer from 'nodemailer'
import { createEmailHandler, publicEmailAccess, readAttachments } from './emailService.js'
import { isLocalAppRequest } from './localRequest.js'

const folder = fs.mkdtempSync(path.join(os.tmpdir(), 'terralink-mail-'))
const secretFile = path.join(folder, 'secret.txt')
fs.writeFileSync(secretFile, 'TOP-SECRET-LINE')
after(() => fs.rmSync(folder, { recursive: true, force: true }))

const pdf = `data:application/pdf;filename=generated.pdf;base64,${Buffer.from('%PDF-1.7 report').toString('base64')}`

/** The real nodemailer builds the real message; it is written to memory, never sent. */
function mailer() {
  const sent = []
  const real = nodemailer.createTransport({ streamTransport: true, buffer: true })
  const handler = createEmailHandler({ SMTP_USER: 'ops@ngo.org', SMTP_PASS: 'x' }, {
    createTransport: () => ({ sendMail: async (message) => { const info = await real.sendMail(message); sent.push(info.message.toString()); return { messageId: info.messageId, accepted: [message.to] } } }),
  })
  return { sent, send: (message) => handler.send({ to: 'staff@ngo.org', subject: 'Hi', text: 'Hello', ...message }) }
}

test('a report PDF and an invitation still go out', async () => {
  const { send, sent } = mailer()
  await send({ html: '<p>Hello</p>', attachments: [{ filename: 'report.pdf', dataUri: pdf }], icalEvent: 'BEGIN:VCALENDAR\r\nEND:VCALENDAR' })
  assert.match(sent[0], /filename=report\.pdf/)
  assert.match(sent[0], new RegExp(Buffer.from('%PDF-1.7 report').toString('base64')))
  assert.match(sent[0], /text\/calendar/)
})

test('no part of a message can name a file or an address on the server', async () => {
  const { send, sent } = mailer()
  const attempts = [
    { attachments: [{ filename: 'a.txt', dataUri: secretFile }] },
    { attachments: [{ filename: 'a.txt', dataUri: `file://${secretFile}` }] },
    { attachments: [{ filename: 'a.txt', dataUri: 'http://169.254.169.254/latest/meta-data' }] },
    { attachments: [{ filename: 'a.txt', dataUri: { path: secretFile } }] },
    { attachments: { dataUri: secretFile } },
    { text: { path: secretFile } },
    { html: { path: secretFile } },
    { icalEvent: { path: secretFile } },
    { subject: { path: secretFile } },
  ]
  for (const attempt of attempts) await assert.rejects(send(attempt), Error, JSON.stringify(attempt))
  assert.equal(sent.length, 0)
})

test('attachments are limited in kind, number and size', () => {
  assert.deepEqual(readAttachments(undefined), [])
  assert.throws(() => readAttachments([{ filename: 'a.html', dataUri: 'data:text/html;base64,PGI+' }]), /Only PDF/)
  assert.throws(() => readAttachments(Array(6).fill({ dataUri: pdf })), /up to 5/)
  assert.throws(() => readAttachments([{ dataUri: `data:application/pdf;base64,${'A'.repeat(21 * 1024 * 1024)}` }]), /15 MB/)
  assert.equal(readAttachments([{ filename: '../../x\r\ny.pdf', dataUri: pdf }])[0].filename.includes('/'), false)
})

test('the public demo writes only to listed recipients, and to nobody without a list', () => {
  assert.equal(publicEmailAccess({ ALLOW_PUBLIC_DEMO_EMAIL: 'true' }).enabled, false)
  assert.equal(publicEmailAccess({ DEMO_EMAIL_RECIPIENTS: 'a@ngo.org' }).enabled, false)
  const access = publicEmailAccess({ ALLOW_PUBLIC_DEMO_EMAIL: 'true', DEMO_EMAIL_RECIPIENTS: 'a@ngo.org,@lakes.org' })
  assert.equal(access.enabled, true)
  assert.deepEqual(['A@ngo.org', 'b@lakes.org', 'b@ngo.org', 'b@x-lakes.org', 'x@evil.org,b@lakes.org', ''].map((to) => access.allows(to)), [true, true, false, false, false, false])
})

test('the local server sends mail only for its own page on this computer', () => {
  const request = (changes = {}, headers = {}) => ({ socket: { remoteAddress: '127.0.0.1' }, headers: { host: 'localhost:5173', origin: 'http://localhost:5173', 'content-type': 'application/json', ...headers }, ...changes })
  assert.equal(isLocalAppRequest(request()), true)
  assert.equal(isLocalAppRequest(request({ socket: { remoteAddress: '::ffff:127.0.0.1' } })), true)
  assert.equal(isLocalAppRequest(request({ socket: { remoteAddress: '192.168.0.7' } })), false)
  assert.equal(isLocalAppRequest(request({}, { origin: 'https://evil.example' })), false)
  assert.equal(isLocalAppRequest(request({}, { origin: 'null' })), false)
  assert.equal(isLocalAppRequest(request({}, { host: 'evil.example:5173', origin: 'http://evil.example:5173' })), false)
  assert.equal(isLocalAppRequest(request({}, { 'content-type': 'text/plain' })), false)
})
