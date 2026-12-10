import assert from 'node:assert/strict'
import fs from 'node:fs'
import os from 'node:os'
import path from 'node:path'
import { test } from 'node:test'
import { apiSource, fileSource, usesApi } from './workspaceSource.js'

const reply = (status, body, etag) => ({ status, ok: status >= 200 && status < 300, headers: { get: () => etag ?? null }, json: async () => body })

test('the API is used only when both its address and the token are set', () => {
  assert.equal(usesApi({ TERRALINK_API_URL: 'http://a', WORKSPACE_SERVICE_TOKEN: 't' }), true)
  assert.equal(usesApi({ TERRALINK_API_URL: 'http://a' }), false)
  assert.equal(usesApi({ WORKSPACE_SERVICE_TOKEN: 't', TERRALINK_API_URL: '  ' }), false)
})

test('it sends the token, then the etag, and keeps its copy on a 304', async () => {
  const calls = []
  const queue = [reply(200, { tasks: [] }, '"v1"'), reply(304), reply(200, { tasks: [1] }, '"v2"')]
  const source = apiSource({ apiUrl: 'http://api.test/api/v1/', token: ' secret ', fetchImpl: async (url, init) => { calls.push({ url, headers: init.headers }); return queue.shift() } })
  const first = await source.read()
  assert.equal(calls[0].url, 'http://api.test/api/v1/service/workspace')
  assert.deepEqual(calls[0].headers, { Authorization: 'Bearer secret' })
  assert.equal(await source.read(), first)
  assert.equal(calls[1].headers['If-None-Match'], '"v1"')
  assert.deepEqual(await source.read(), { rev: '"v2"', data: { tasks: [1] } })
})

test('a refusal is an error that says what to check', async () => {
  const source = apiSource({ apiUrl: 'http://api.test', token: 't', fetchImpl: async () => reply(401, {}) })
  await assert.rejects(source.read(), /401.*WORKSPACE_SERVICE_TOKEN/)
})

test('the file is read as it is, and a missing or half-written one is nothing yet', async () => {
  const dir = fs.mkdtempSync(path.join(os.tmpdir(), 'bot-'))
  const file = path.join(dir, 'workspace.json')
  assert.equal(await fileSource(file).read(), null)
  fs.writeFileSync(file, '{"rev": 3, "data": {"tasks": []}}')
  assert.deepEqual(await fileSource(file).read(), { rev: 3, data: { tasks: [] } })
  fs.writeFileSync(file, '{"rev": 4, "da')
  assert.equal(await fileSource(file).read(), null)
  fs.rmSync(dir, { recursive: true })
})
