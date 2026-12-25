import assert from 'node:assert/strict'
import { test } from 'node:test'
import { demoRoleForEmail, ROLES, safeNextPath } from '../roles.js'

test('the demo takes the role from the email, ignoring case and spaces', () => {
  assert.equal(demoRoleForEmail(ROLES.manager.user.email), 'manager')
  assert.equal(demoRoleForEmail(`  ${ROLES.coordinator.user.email.toUpperCase()} `), 'coordinator')
})

test('an email the demo does not know gets no role, and the server-only roles are never handed out', () => {
  assert.equal(demoRoleForEmail('someone@example.com'), null)
  assert.equal(demoRoleForEmail(''), null)
  assert.equal(demoRoleForEmail(null), null)
  assert.equal(demoRoleForEmail(undefined), null)
  // The admin and volunteer roles have no demo email, and an empty email must not match them.
  assert.equal(ROLES.admin.user.email, '')
  assert.equal(demoRoleForEmail('   '), null)
})

test('a next path stays inside the app: backslash and tab tricks that browsers read as "//evil" are refused', () => {
  for (const ok of ['/community', '/tasks?task=TL-7', '/sites/hatirjheel#budget', '/']) assert.equal(safeNextPath(ok), ok, ok)
  const backslash = String.fromCharCode(92) // a browser reads it as a forward slash in an address
  const tab = String.fromCharCode(9) // and ignores tabs and line breaks inside one
  const lineBreak = String.fromCharCode(10)
  const bad = ['//evil.example', `/${backslash}evil.example`, `/${tab}/evil.example`, `/${lineBreak}/evil.example`, 'https://evil.example', 'evil.example', '', null, undefined, 42, `/${backslash}${backslash}evil.example`]
  for (const value of bad) assert.equal(safeNextPath(value), null, JSON.stringify(value))
})
