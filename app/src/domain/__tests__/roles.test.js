import assert from 'node:assert/strict'
import { test } from 'node:test'
import { demoRoleForEmail, ROLES } from '../roles.js'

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
