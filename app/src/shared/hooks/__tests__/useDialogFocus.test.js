import assert from 'node:assert/strict'
import { test } from 'node:test'
import { trapTarget } from '../useDialogFocus.js'

const [first, middle, last] = [{ id: 'first' }, { id: 'middle' }, { id: 'last' }]
const items = [first, middle, last]

test('Tab on the last control goes round to the first, and Shift+Tab on the first goes to the last', () => {
  assert.equal(trapTarget({ items, active: last, shift: false, inside: true }), first)
  assert.equal(trapTarget({ items, active: first, shift: true, inside: true }), last)
})

test('Tab in the middle of the dialog is left to the browser', () => {
  assert.equal(trapTarget({ items, active: middle, shift: false, inside: true }), null)
  assert.equal(trapTarget({ items, active: middle, shift: true, inside: true }), null)
  assert.equal(trapTarget({ items, active: first, shift: false, inside: true }), null) // forwards from the first is fine
  assert.equal(trapTarget({ items, active: last, shift: true, inside: true }), null) // backwards from the last is fine
})

test('focus that has left the dialog (the page behind) is brought back into it', () => {
  assert.equal(trapTarget({ items, active: { id: 'page' }, shift: false, inside: false }), first)
  assert.equal(trapTarget({ items, active: { id: 'page' }, shift: true, inside: false }), last)
})

test('a dialog with nothing to focus keeps focus on itself instead of letting Tab reach the page', () => {
  assert.equal(trapTarget({ items: [], active: null, shift: false, inside: false }), 'dialog')
  assert.equal(trapTarget({ items: [], active: null, shift: true, inside: true }), 'dialog')
})

test('with a single control Tab stays on it either way', () => {
  assert.equal(trapTarget({ items: [first], active: first, shift: false, inside: true }), first)
  assert.equal(trapTarget({ items: [first], active: first, shift: true, inside: true }), first)
})
