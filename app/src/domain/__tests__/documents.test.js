import assert from 'node:assert/strict'
import { test } from 'node:test'
import { DOCUMENT_STATUS, documentStatus, fileNameToTitle, isPdf, isWorking } from '../documents.js'

test('every stage has words and a colour, and an unknown one reads as failed rather than blank', () => {
  for (const stage of ['queued', 'processing', 'ready', 'failed']) assert.ok(DOCUMENT_STATUS[stage].label && DOCUMENT_STATUS[stage].tone)
  assert.equal(documentStatus({ status: 'ready' }).label, 'Ready')
  assert.equal(documentStatus({ status: 'something-new' }).label, 'Failed')
  assert.equal(documentStatus(undefined).label, 'Failed')
})

test('the page keeps looking only while the server is still reading something', () => {
  assert.equal(isWorking({ status: 'queued' }), true)
  assert.equal(isWorking({ status: 'processing' }), true)
  assert.equal(isWorking({ status: 'ready' }), false)
  assert.equal(isWorking({ status: 'failed' }), false)
  assert.equal(isWorking(null), false)
})

test('a file name becomes a readable title', () => {
  assert.equal(fileNameToTitle('water_act-2013.pdf'), 'Water act 2013')
  assert.equal(fileNameToTitle('Ramsar Handbook.PDF'), 'Ramsar Handbook')
  assert.equal(fileNameToTitle(''), '')
  assert.equal(fileNameToTitle(undefined), '')
})

test('only a PDF is accepted, by type or by name', () => {
  assert.equal(isPdf({ name: 'a.pdf', type: 'application/pdf' }), true)
  assert.equal(isPdf({ name: 'scan.PDF', type: '' }), true)
  assert.equal(isPdf({ name: 'photo.jpg', type: 'image/jpeg' }), false)
  assert.equal(isPdf(null), false)
})
