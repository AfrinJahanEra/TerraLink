import assert from 'node:assert/strict'
import { test } from 'node:test'
import { findNearbyOpenReports } from '../duplicates.js'
import { categoryRequiresWaste, priorityForReport, validateReportForm } from '../reportRules.js'

const cleanPhoto = { url: 'blob:1', analysis: { hasWaste: false, types: [] } }
const wastePhoto = { url: 'blob:2', analysis: { hasWaste: true, types: ['Plastic'] } }
const scanningPhoto = { url: 'blob:3', analysis: null }

const baseForm = {
  photos: [cleanPhoto],
  category: 'water_pollution',
  observedAt: '2026-12-24',
  today: '2026-12-24',
  description: 'Dark oily discharge entering the south channel near the bridge.',
  location: [23.7465, 90.376],
}

test('only waste_dumping requires visible solid waste in the photo check', () => {
  assert.equal(categoryRequiresWaste('waste_dumping'), true)
  for (const category of ['water_pollution', 'encroachment', 'water_level', 'other', '']) {
    assert.equal(categoryRequiresWaste(category), false)
  }
})

test('water pollution and other non-waste categories submit cleanly with a non-waste photo', () => {
  for (const category of ['water_pollution', 'encroachment', 'water_level', 'other']) {
    assert.deepEqual(validateReportForm({ ...baseForm, category }), {})
  }
})

test('waste_dumping still refuses a photo with no detected waste and accepts one with waste', () => {
  const refused = validateReportForm({ ...baseForm, category: 'waste_dumping', photos: [cleanPhoto] })
  assert.match(refused.photos, /No waste found/i)

  assert.deepEqual(validateReportForm({ ...baseForm, category: 'waste_dumping', photos: [wastePhoto] }), {})
  assert.deepEqual(validateReportForm({ ...baseForm, category: 'waste_dumping', photos: [cleanPhoto, wastePhoto] }), {})
})

test('missing or still-scanning photos are still validated for every category', () => {
  assert.equal(validateReportForm({ ...baseForm, photos: [] }).photos, 'This field is required.')
  assert.match(validateReportForm({ ...baseForm, photos: [scanningPhoto] }).photos, /still being checked/i)
})

test('nearby duplicate matching still includes open water_pollution reports without detected solid waste', () => {
  const now = Date.parse('2026-12-24T12:00:00Z')
  const openPollution = {
    id: 'RPT-50',
    category: 'water_pollution',
    status: 'pending',
    latitude: 23.7465,
    longitude: 90.376,
    createdAt: '2026-12-24T10:00:00Z',
    aiAnalysis: { hasWaste: false, types: [] },
  }
  const matches = findNearbyOpenReports(
    { latitude: 23.7465, longitude: 90.376, category: 'water_pollution', types: [] },
    [openPollution],
    { now },
  )
  assert.equal(matches.length, 1)
  assert.equal(matches[0].report.id, 'RPT-50')
})

test('priorityForReport maps photo-check severity to task priority instead of always defaulting to High', () => {
  assert.equal(priorityForReport({ aiAnalysis: { severity: 'low' } }), 'Low')
  assert.equal(priorityForReport({ aiAnalysis: { severity: 'medium' } }), 'Medium')
  assert.equal(priorityForReport({ aiAnalysis: { severity: 'high' } }), 'High')
  assert.equal(priorityForReport({ aiAnalysis: { severity: 'MEDIUM' } }), 'Medium')
  assert.equal(priorityForReport({ aiAnalysis: null }), 'Medium')
  assert.equal(priorityForReport(null), 'Medium')
})

test('validateReportForm requires an explicit map pin even after selecting a lake', () => {
  const noPinWithLake = validateReportForm({ ...baseForm, siteId: 'dhanmondi-lake', location: null })
  assert.match(noPinWithLake.location, /Tap the map to place the pin at the exact spot/i)

  const noPinNoLake = validateReportForm({ ...baseForm, siteId: '', location: null })
  assert.match(noPinNoLake.location, /Tap the map/i)
})
