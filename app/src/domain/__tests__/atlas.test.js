import assert from 'node:assert/strict'
import { test } from 'node:test'
import {
  METRICS, NO_DATA_COLOR, binCounts, binIndex, binLabels, colorFor, districtChartRows, formatValue, lakeChartRows, latestMeasured,
  lakeIsReliable, metricFor, metricValue, monthLabel, nationalFigures, recordsOverlap, reportsUpTo, stepFigures, timelineSteps, topLosses, yearOnYear,
} from '../atlas.js'

const district = { id: 'dhaka', areaKm2: 1000 }
const other = { id: 'gazipur', areaKm2: 2000 }
const series = (permanent, seasonal, noData) => ({ permanent, seasonal, noData })
const country = {
  years: { jrc: [2000, 2001, 2002], dw: [2016, 2017] },
  districts: {
    dhaka: { jrc: series([40, 30, 20], [60, 50, 40], [0, 10, 300]), dw: series([25, 24], [35, 30], [0, 0]), change: { lost: 30, gained: 5, toSeasonal: 2 } },
    gazipur: { jrc: series([10, 10, 10], [10, 10, 10], [0, 0, 0]), dw: series([5, 5], [5, 5], [0, 0]), change: { lost: 4, gained: 1, toSeasonal: 0 } },
  },
}
const monthly = {
  districts: {
    dhaka: { jrc: { w: [Array(12).fill(50), Array(12).fill(40), Array(12).fill(30)], n: [Array(12).fill(0), [600, ...Array(11).fill(0)], Array(12).fill(0)] } },
  },
}
const yearStep = (index, year = 2000 + index) => ({ index, year, month: null })

test('values fall in the band of the thresholds they reach', () => {
  assert.equal(binIndex(1.9, [2, 5, 10, 20]), 0)
  assert.equal(binIndex(2, [2, 5, 10, 20]), 1)
  assert.equal(binIndex(20, [2, 5, 10, 20]), 4)
  assert.equal(binIndex(-30, METRICS.change.thresholds), 0)
  assert.equal(binIndex(0, METRICS.change.thresholds), 2)
})

test('every metric has one more colour than thresholds, and legend labels to match', () => {
  for (const metric of Object.values(METRICS)) {
    assert.equal(metric.colors.length, metric.thresholds.length + 1, metric.id)
    assert.equal(binLabels(metric).length, metric.colors.length, metric.id)
  }
  assert.deepEqual(binLabels(METRICS.water), ['under 2%', '2% to 5%', '5% to 10%', '10% to 20%', '20% and over'])
  assert.deepEqual(binLabels(METRICS.change)[0], 'under -20%')
  assert.deepEqual(binLabels(METRICS.lost).at(-1), '20 km² and over')
})

test('the timeline has a step per year, or per month of each year', () => {
  assert.deepEqual(timelineSteps([2020, 2021], false).map((step) => step.id), ['2020', '2021'])
  const months = timelineSteps([2020, 2021], true)
  assert.equal(months.length, 24)
  assert.deepEqual(months[13], { id: '2021-02', year: 2021, index: 1, month: 1, label: 'Feb 2021' })
  assert.equal(monthLabel('2025-12'), 'Dec 2025')
})

test('a record that covers only part of a district is judged against what it covers', () => {
  // Landsat's yearly layer covers 100 km2 of a 1000 km2 district; 60 of those are unseen, though that is only 6% of the district.
  const partial = { permanent: [10], seasonal: [20], noData: [60], extent: [100] }
  assert.equal(stepFigures(partial, null, yearStep(0), 1000).seen, false)
  assert.equal(stepFigures({ ...partial, noData: [20] }, null, yearStep(0), 1000).seen, true)
  assert.equal(stepFigures({ ...partial, extent: undefined }, null, yearStep(0), 1000).seen, true) // no extent: the whole district
})

test('a year with too much of the district unseen is not given a value', () => {
  assert.deepEqual(stepFigures(country.districts.dhaka.jrc, null, yearStep(0), 1000), { water: 100, permanent: 40, seasonal: 60, noData: 0, seen: true })
  assert.equal(stepFigures(country.districts.dhaka.jrc, null, yearStep(2), 1000).seen, false) // 300 of 1000 km2 unseen
  assert.equal(metricValue('water', { district, country, source: 'jrc', step: yearStep(2) }), null)
  assert.equal(colorFor(METRICS.water, null), NO_DATA_COLOR)
  assert.equal(formatValue(METRICS.water, null), 'Too little clear data')
})

test('water share, permanent share and change are worked out from the same record', () => {
  assert.equal(metricValue('water', { district, country, source: 'jrc', step: yearStep(1) }), 8) // 80 of 1000 km2
  assert.equal(metricValue('permanent', { district, country, source: 'jrc', step: yearStep(1) }), 3)
  assert.equal(metricValue('change', { district, country, source: 'jrc', step: yearStep(1) }), -20) // 80 against 100
  assert.equal(metricValue('change', { district, country, source: 'dw', step: { index: 1, year: 2017, month: null } }), -10) // 54 against 60
  assert.equal(metricValue('lost', { district, country, source: 'dw', step: yearStep(0) }), 30)
})

test('months use the monthly water, and a month mostly unseen is greyed out', () => {
  const march2000 = { index: 0, year: 2000, month: 2 }
  assert.equal(metricValue('water', { district, country, monthly, source: 'jrc', step: march2000 }), 5)
  assert.equal(metricValue('permanent', { district, country, monthly, source: 'jrc', step: march2000 }), null)
  assert.equal(metricValue('water', { district, country, monthly, source: 'jrc', step: { index: 1, year: 2001, month: 0 } }), null) // 600 unseen
  // Change in a month compares with the same month of the first year.
  assert.equal(metricValue('change', { district, country, monthly, source: 'jrc', step: { index: 2, year: 2002, month: 2 } }), -40)
  assert.equal(metricValue('water', { district: other, country, monthly, source: 'jrc', step: march2000 }), null) // no monthly figures
})

test('national totals leave out the districts that could not be seen', () => {
  const totals = nationalFigures(country, null, [district, other], 'jrc', yearStep(2))
  assert.deepEqual(totals, { water: 20, permanent: 10, seen: 1, unseen: 1 })
  assert.deepEqual(binCounts(METRICS.water, [1, 3, null, 25, 30]), { counts: [1, 1, 0, 0, 2], missing: 1 })
})

test('chart rows keep each record in its own keys and sort by year', () => {
  const rows = districtChartRows(country, 'dhaka', 1000)
  assert.deepEqual(rows.map((row) => row.year), [2000, 2001, 2002, 2016, 2017])
  assert.deepEqual(rows[0], { year: 2000, jrcWater: 100, jrcPermanent: 40 })
  assert.deepEqual(rows[2], { year: 2002, jrcWater: null, jrcPermanent: null }) // 300 of 1000 km2 unseen: a gap, not zero
  assert.deepEqual(rows[3], { year: 2016, dwWater: 60, dwPermanent: 25 })
  assert.deepEqual(topLosses(country, [other, district]).map((row) => row.district.id), ['dhaka', 'gazipur'])
})

const measured = (m, waterHa, uncertaintyHa = 1, waste = undefined, quality = 'suitable') => ({ m, status: 'measured', quality, waterHa, uncertaintyHa, ...(waste ? { waste } : {}) })
const months = (list, extra = {}) => ({ measurable: true, months: list, ...extra })

test('a lake month is compared with the same month a year earlier, using the edge uncertainty', () => {
  const lake = months([measured('2024-02', 60, 1.5), ...Array.from({ length: 11 }, (_, i) => ({ m: `x${i}`, status: 'cloudy' })), measured('2025-02', 57, 1.5)])
  const trend = yearOnYear(lake, 12)
  assert.equal(trend.verdict, 'decrease')
  assert.equal(trend.delta, -3)
  const close = months([measured('2024-02', 60, 2), ...lake.months.slice(1, 12), measured('2025-02', 58, 2)])
  assert.equal(yearOnYear(close, 12).verdict, 'within_uncertainty') // 2 ha against ± 2.8
  assert.equal(yearOnYear(lake, 5), null) // a cloudy month has nothing to compare
  const hazy = months([measured('2024-02', 60, 1.5, undefined, 'limited'), ...lake.months.slice(1)])
  assert.equal(yearOnYear(hazy, 12), null) // a month of limited quality is not compared
  assert.equal(yearOnYear(months(lake.months, { reliable: false }), 12), null) // nor is a lake the satellite cannot follow
  assert.equal(lakeIsReliable(months([], { reliable: false })), false)
  assert.equal(lakeIsReliable({ measurable: false }), false)
})

test('lake chart rows leave gaps for unmeasured months and turn shares into percent', () => {
  const lake = months([measured('2025-01', 10, 0.5, { debris: 0.01, floatingVegetation: 0.25, usablePct: 90 }), { m: '2025-02', status: 'cloudy' }, measured('2025-03', 11, 0.5, { usablePct: 30 })])
  const rows = lakeChartRows(lake)
  assert.deepEqual(rows[0], { m: '2025-01', water: 10, band: [9.5, 10.5], limited: null, plants: 25, debris: 1 })
  assert.deepEqual(rows[1], { m: '2025-02', water: null, band: null, limited: null, plants: null, debris: null })
  assert.equal(rows[2].plants, null) // too little of the lake was seen for the waste model
  assert.equal(latestMeasured(lake), 2)
  // A month of limited quality is a dot apart from the line, never part of it.
  const hazy = months([measured('2025-01', 60), measured('2025-02', 0.6, 0.1, { debris: 0.4, floatingVegetation: 0 }, 'limited')])
  assert.deepEqual(lakeChartRows(hazy)[1], { m: '2025-02', water: null, band: null, limited: 0.6, plants: null, debris: null })
  assert.equal(latestMeasured(hazy), 1)
  assert.equal(latestMeasured(hazy, true), 0)
  assert.equal(latestMeasured(months([{ m: '2025-01', status: 'cloudy' }])), -1)
})

test('reports are shown up to the end of the step, newest first, never rejected ones', () => {
  const reports = [
    { id: 'a', status: 'verified', observedAt: '2025-01-10T00:00:00+06:00' },
    { id: 'b', status: 'rejected', observedAt: '2025-01-11T00:00:00+06:00' },
    { id: 'c', status: 'pending', observedAt: '2025-02-28T00:00:00+06:00' },
    { id: 'd', status: 'pending', observedAt: '2025-03-01T00:00:00+06:00' },
  ]
  assert.deepEqual(reportsUpTo(reports, { year: 2025, month: 1 }).map((report) => report.id), ['c', 'a'])
  assert.deepEqual(reportsUpTo(reports, { year: 2025, month: null }).map((report) => report.id), ['d', 'c', 'a'])
  assert.deepEqual(reportsUpTo(reports, { year: 2024, month: null }), [])
})

test('the overlap compares the two records only in years both could see the country', () => {
  const both = { years: { jrc: [2016, 2017, 2018], dw: [2017, 2018, 2019] }, districts: { a: {
    jrc: series([10, 10, 10], [10, 10, 10], [0, 0, 900]), // 2018 is mostly unseen by Landsat
    dw: series([20, 20, 20], [40, 20, 20], [0, 0, 0]),
    change: { lost: 0, gained: 0, toSeasonal: 0 },
  } } }
  const result = recordsOverlap(both, [{ id: 'a', areaKm2: 1000 }])
  assert.deepEqual(result, { years: [2017, 2017], low: 3, high: 3 }) // 60 against 20 in 2017 only
  assert.equal(recordsOverlap({ years: { jrc: [2000], dw: [2016] }, districts: both.districts }, [{ id: 'a', areaKm2: 1000 }]), null)
})

test('each satellite record gets colour bands that suit it, with the same number of colours', () => {
  assert.deepEqual(metricFor('water', 'jrc').thresholds, [2, 5, 10, 20])
  assert.deepEqual(metricFor('water', 'dw').thresholds, [5, 10, 20, 40])
  assert.deepEqual(metricFor('change', 'dw').thresholds, METRICS.change.thresholds) // a change in percent needs no rescaling
  for (const source of ['jrc', 'dw']) {
    for (const id of Object.keys(METRICS)) assert.equal(metricFor(id, source).thresholds.length + 1, METRICS[id].colors.length)
  }
})
