import assert from 'node:assert/strict'
import test from 'node:test'
import { BN } from '../bn.js'
import { translate } from '../translate.js'

test('Bangla replaces a known string and English never changes', () => {
  assert.equal(translate('bn', 'Send report'), BN['Send report'])
  assert.equal(translate('en', 'Send report'), 'Send report')
})

test('a string with no translation stays as written instead of breaking the page', () => {
  assert.equal(translate('bn', 'Something not translated yet'), 'Something not translated yet')
})

test('every entry has a real translation, and Object keys like "constructor" are not treated as translations', () => {
  for (const [english, bangla] of Object.entries(BN)) assert.ok(bangla.trim() && bangla !== english, english)
  assert.equal(translate('bn', 'constructor'), 'constructor')
})
