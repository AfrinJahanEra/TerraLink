import assert from 'node:assert/strict'
import { test } from 'node:test'
import { assignmentActions, canAsk, formProgress, missingFromDraft, nextMilestone, siteSummary, sitesBody, unmarkedSites, verifyUrl, withChoice } from '../volunteer.js'

const whole = { status: 'draft', missing: [] }

test('the checklist counts what is done from what the server says is missing', () => {
  const empty = formProgress({ missing: ['phone', 'district', 'area', 'has_experience', 'sites'] })
  assert.deepEqual([empty.done, empty.total, empty.complete], [0, 5, false])
  const part = formProgress({ missing: ['district', 'experience'] })
  assert.deepEqual(part.steps.map((step) => [step.id, step.done]), [['phone', true], ['district', false], ['area', true], ['experience', false], ['sites', true]])
  assert.equal(part.done, 3)
  assert.equal(formProgress(whole).complete, true)
  assert.equal(formProgress(null).done, 0) // nothing loaded yet: nothing is done
})

test('the request can be sent only from a whole form that is not waiting or settled', () => {
  assert.equal(canAsk(whole), true)
  assert.equal(canAsk({ status: 'rejected', missing: [] }), true) // after a refusal they can ask again
  for (const status of ['pending', 'approved', 'suspended']) assert.equal(canAsk({ status, missing: [] }), false, status)
  assert.equal(canAsk({ status: 'draft', missing: ['sites'] }), false)
  assert.equal(canAsk(null), false)
})

test('the next milestone is the first one not reached yet', () => {
  assert.deepEqual(nextMilestone(0), { goal: 5, remaining: 5 })
  assert.deepEqual(nextMilestone(4), { goal: 5, remaining: 1 })
  assert.deepEqual(nextMilestone(5), { goal: 10, remaining: 5 })
  assert.equal(nextMilestone(25), null)
})

test('the manager can complete an accepted assignment and cancel one that is still open', () => {
  assert.deepEqual(assignmentActions({ status: 'offered' }), { complete: false, cancel: true })
  assert.deepEqual(assignmentActions({ status: 'accepted' }), { complete: true, cancel: true })
  for (const status of ['declined', 'completed', 'cancelled']) assert.deepEqual(assignmentActions({ status }), { complete: false, cancel: false })
})

test('a certificate is checked at an address that carries its code', () => {
  assert.equal(verifyUrl('https://terralink.example/', 'TLC-AAAA-BBBB-CCCC'), 'https://terralink.example/verify/TLC-AAAA-BBBB-CCCC')
})

test('choosing a lake adds it, changing its kind keeps its note, and clearing removes it', () => {
  let chosen = withChoice([], 'ramna-lake', 'interested')
  assert.deepEqual(chosen, [{ site_id: 'ramna-lake', kind: 'interested', note: null }])
  chosen = withChoice([{ site_id: 'ramna-lake', kind: 'interested', note: 'weekends' }], 'ramna-lake', 'available')
  assert.deepEqual(chosen, [{ site_id: 'ramna-lake', kind: 'available', note: 'weekends' }])
  assert.deepEqual(withChoice(chosen, 'ramna-lake', null), [])
  assert.deepEqual(sitesBody([{ site_id: 'a', kind: 'available', note: '' }]), { sites: [{ site_id: 'a', kind: 'available', note: null }] })
})

test('the summary and the unmarked list read the same choices', () => {
  const chosen = [{ site_id: 'a', kind: 'available' }, { site_id: 'b', kind: 'interested' }, { site_id: 'c', kind: 'available' }]
  assert.equal(siteSummary(chosen), '2 available · 1 interested')
  assert.equal(siteSummary([]), 'No lakes')
  assert.deepEqual(unmarkedSites([{ id: 'a' }, { id: 'z' }], chosen), [{ id: 'z' }])
})

test('the checklist follows the form as typed, with the same rules as the server', () => {
  const full = { phone: '0171', district: 'Dhaka', area: 'Mirpur', has_experience: true, experience: 'Pond clean-up' }
  const lake = [{ site_id: 'a' }]
  assert.deepEqual(missingFromDraft(full, lake), [])
  assert.deepEqual(missingFromDraft({ phone: '', district: ' ', area: null, has_experience: null, experience: '' }, []), ['phone', 'district', 'area', 'has_experience', 'sites'])
  assert.deepEqual(missingFromDraft({ ...full, has_experience: false, experience: '' }, lake), []) // "no" is an answer
  assert.deepEqual(missingFromDraft({ ...full, experience: '  ' }, lake), ['experience'])
})
