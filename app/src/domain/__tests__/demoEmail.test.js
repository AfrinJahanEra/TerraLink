import assert from 'node:assert/strict'
import { test } from 'node:test'
import { initialTeamMembers } from '../../data/operations.js'
import { isDemoEmail, sanitizeDemoMembers } from '../demoEmail.js'
import { ROLES } from '../roles.js'

test('isDemoEmail recognises reserved and demo domains and rejects real domains', () => {
  for (const safe of [
    'manager@terralink.demo',
    'COORDINATOR@TERRALINK.DEMO',
    '  resident@example.org ',
    'user@example.com',
    'ops@sub.example.net',
    'sink@terralink.invalid',
    'qa@terralink.test',
    'dev@localhost',
  ]) {
    assert.equal(isDemoEmail(safe), true, `expected ${safe} to be treated as demo email`)
  }

  for (const unsafe of [
    'someone@gmail.com',
    'person@iut-dhaka.edu',
    'team@terralink.org',
    'not-an-email',
    '@terralink.demo',
    'user@',
    '',
    null,
    undefined,
  ]) {
    assert.equal(isDemoEmail(unsafe), false, `expected ${unsafe} not to be treated as demo email`)
  }
})

test('all seeded demo team members use safe demo email addresses', () => {
  for (const member of initialTeamMembers) {
    assert.equal(
      isDemoEmail(member.email),
      true,
      `seeded member ${member.id} (${member.name}) must use a demo email, got ${member.email}`,
    )
  }

  const rahim = initialTeamMembers.find((member) => member.id === 'member-rahim')
  assert.equal(rahim?.email, ROLES.coordinator.user.email)
})

test('sanitizeDemoMembers replaces stale real emails on built-in members without clobbering custom entries', () => {
  const saved = [
    { id: 'member-rahim', name: 'Rahim Uddin', email: 'someone.real@gmail.com' },
    { id: 'member-farzana', name: 'Afrin Jahan Era', email: 'person@iut-dhaka.edu' },
    { id: 'member-imran', name: 'Imran Hossain', email: 'imran-custom@terralink.demo' },
    { id: 'member-custom-1', name: 'Guest', email: 'guest@partner.org' },
  ]

  const cleaned = sanitizeDemoMembers(saved, initialTeamMembers)
  assert.equal(cleaned.find((m) => m.id === 'member-rahim').email, 'coordinator@terralink.demo')
  assert.equal(cleaned.find((m) => m.id === 'member-farzana').email, 'afrin@terralink.demo')
  assert.equal(cleaned.find((m) => m.id === 'member-imran').email, 'imran-custom@terralink.demo')
  assert.equal(cleaned.find((m) => m.id === 'member-custom-1').email, 'guest@partner.org')
})
