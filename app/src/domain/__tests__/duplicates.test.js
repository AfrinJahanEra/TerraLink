import assert from 'node:assert/strict'
import { test } from 'node:test'
import { daysAgoLabel, findNearbyOpenReports, reportDescriptions } from '../duplicates.js'

const NOW = Date.parse('2026-12-13T12:00:00+06:00')
const HERE = { latitude: 23.8005, longitude: 90.4006, category: 'waste_dumping', types: ['Plastic'] }
// About 0.00001 degrees of longitude is 1 m here.
const east = (metres) => 90.4006 + metres / 101900

function report(id, changes = {}) {
  return {
    id,
    category: 'waste_dumping',
    status: 'pending',
    latitude: 23.8005,
    longitude: east(10),
    createdAt: '2026-12-10T09:00:00+06:00',
    aiAnalysis: { hasWaste: true, types: ['Plastic'] },
    ...changes,
  }
}

const ids = (matches) => matches.map((match) => match.report.id)

test('an open report of the same kind close by is offered, with its distance and age', () => {
  const [match] = findNearbyOpenReports(HERE, [report('RPT-1')], { now: NOW })
  assert.equal(match.report.id, 'RPT-1')
  assert.ok(match.metres >= 9 && match.metres <= 11)
  assert.equal(match.daysAgo, 3)
  assert.deepEqual(match.sharedTypes, ['Plastic'])
})

test('reports too far, too old, of another kind or no longer open are left out', () => {
  const reports = [
    report('far', { longitude: east(60) }),
    report('old', { createdAt: '2026-11-01T09:00:00+06:00' }),
    report('other kind', { category: 'encroachment' }),
    report('rejected', { status: 'rejected' }),
    report('fixed', { resolved: true }),
    report('fixed on the public map', { stage: 'resolved' }),
    report('merged', { mergedInto: 'RPT-1' }),
    report('clean photo', { aiAnalysis: { hasWaste: false, types: [] } }),
    report('no pin', { latitude: null }),
  ]
  assert.deepEqual(findNearbyOpenReports(HERE, reports, { now: NOW }), [])
})

test('a report with no photo scan is still offered', () => {
  const unscanned = report('RPT-2', { aiAnalysis: undefined })
  assert.deepEqual(ids(findNearbyOpenReports(HERE, [unscanned], { now: NOW })), ['RPT-2'])
})

test('the same waste type comes first, then the nearest, and at most three', () => {
  const reports = [
    report('near, other type', { longitude: east(5), aiAnalysis: { hasWaste: true, types: ['Metal'] } }),
    report('far, same type', { longitude: east(40) }),
    report('mid, same type', { longitude: east(20) }),
    report('nearest, other type', { longitude: east(2), aiAnalysis: { hasWaste: true, types: ['Glass'] } }),
  ]
  assert.deepEqual(ids(findNearbyOpenReports(HERE, reports, { now: NOW })), [
    'mid, same type',
    'far, same type',
    'nearest, other type',
  ])
})

test('with no pin or no kind chosen there is nothing to compare', () => {
  assert.deepEqual(findNearbyOpenReports({ ...HERE, latitude: '' }, [report('RPT-1')], { now: NOW }), [])
  assert.deepEqual(findNearbyOpenReports({ ...HERE, category: '' }, [report('RPT-1')], { now: NOW }), [])
})

test('the age reads as words', () => {
  assert.equal(daysAgoLabel(0), 'today')
  assert.equal(daysAgoLabel(1), 'yesterday')
  assert.equal(daysAgoLabel(12), '12 days ago')
})

test('a report lists its own description first, then each other resident oldest first', () => {
  const report = {
    description: 'Plastic heap by the bridge',
    createdAt: '2026-12-01T09:00:00+06:00',
    reporter: { name: 'Karim', contact: '', email: '' },
    followers: [
      { name: '', contact: '01812345678', email: '', description: 'Bigger now', at: '2026-12-09T10:00:00+06:00' },
      { name: 'Rina', contact: '', email: '', description: 'Smells too', at: '2026-12-03T10:00:00+06:00' },
    ],
  }
  assert.deepEqual(reportDescriptions(report).map((item) => item.description), ['Plastic heap by the bridge', 'Smells too', 'Bigger now'])
  assert.equal(reportDescriptions(report)[1].who.name, 'Rina')
  assert.deepEqual(reportDescriptions({ description: 'Only one' }).map((item) => item.description), ['Only one'])
})
