import assert from 'node:assert/strict'
import { test } from 'node:test'
import { answerMemberQuestion } from '../engine/memberAnswers.js'

const base = { hasLogin: true, canSignIn: true, deactivated: false, availability: 'available', openTasks: 0, managerId: null }
const members = [
  { ...base, id: 'a', name: 'TerraLink Admin', role: 'Office Operator', appRole: 'admin', email: 'admin@t.test' },
  { ...base, id: 'm', name: 'Nusrat Jahan', role: 'Project Manager', appRole: 'manager', email: 'nusrat@t.test' },
  { ...base, id: 'c1', name: 'Rahim Uddin', role: 'Field Coordinator', appRole: 'coordinator', email: 'rahim@t.test', capacity: 4, openTasks: 2, managerId: 'm' },
  { ...base, id: 'c2', name: 'Sadia Akter', role: 'Field Coordinator', appRole: null, email: 'sadia@t.test', hasLogin: false, canSignIn: false },
  { ...base, id: 'x', name: 'Former Person', role: 'GIS Analyst', appRole: null, email: 'old@t.test', canSignIn: false, deactivated: true },
]
const ask = (question) => answerMemberQuestion(question, members)
const text = (result) => [result.title, ...result.lines, ...result.bullets].join('\n')

test('a person is described by name or first name', () => {
  for (const question of ['Tell me about Rahim Uddin', "what is Rahim's email?"]) {
    const result = text(ask(question))
    assert.match(result, /rahim@t\.test/)
    assert.match(result, /Open tasks: 2 of 4/)
    assert.match(result, /Reports to: Nusrat Jahan/)
  }
})

test('sign-in, roles and deactivated people are listed', () => {
  assert.deepEqual(ask('Who can sign in?').bullets.map((item) => item.split(' · ')[0]), ['TerraLink Admin', 'Nusrat Jahan', 'Rahim Uddin'])
  assert.match(text(ask('who cannot sign in')), /Sadia Akter/)
  assert.equal(ask('Who are the field coordinators?').bullets.length, 2)
  assert.match(text(ask('Who is deactivated?')), /Former Person/)
  assert.match(ask('team summary').title, /^4 active members, 3 can sign in$/)
})

test('the reporting line is answered, not mistaken for a community report', () => {
  const result = ask('Who reports to Nusrat Jahan?')
  assert.equal(result.access, 'members')
  assert.deepEqual(result.bullets.map((item) => item.split(' · ')[0]), ['Rahim Uddin'])
})

test('programme questions are declined', () => {
  for (const question of ['How is the overall budget?', 'Show details of TL-105', 'How is Dhanmondi Lake?', 'Which reports are awaiting review?', "What is Rahim's expense total?"]) {
    assert.equal(ask(question).access, 'denied', question)
  }
})
