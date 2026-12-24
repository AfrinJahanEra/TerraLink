import assert from 'node:assert/strict'
import { test } from 'node:test'
import { analyseScene, compareObservations } from '../sentinel.js'

function makeTestRaster({ width = 10, height = 10, greenVal = 800, nirVal = 200, sclVal = 6, sclWaterRows = height } = {}) {
  const total = width * height
  const green = new Uint16Array(total).fill(greenVal)
  const nir = new Uint16Array(total).fill(nirVal)
  const scl = new Uint8Array(total).fill(5)
  for (let row = 0; row < sclWaterRows; row += 1) {
    for (let col = 0; col < width; col += 1) {
      scl[row * width + col] = sclVal
    }
  }
  return {
    originX: 0,
    originY: height * 10,
    resolution: 10,
    width,
    height,
    green,
    nir,
    scl,
    scale: 0.0001,
    offset: 0,
    toUtm: { forward: ([lon, lat]) => [lon, lat] },
  }
}

const squareSite = {
  areaHa: 11.13,
  // In stubbed UTM coordinates [lat, lon] -> forward([lon, lat]) = [lon, lat], covering 0..100 x 0..100.
  boundary: [[0, 0], [0, 100], [100, 100], [100, 0]],
  boundaryHoles: [],
}

test('analyseScene downgrades moderate NDWI/SCL disagreement to limited and severe (<50%) to unavailable', () => {
  // 100% agreement -> suitable
  const good = analyseScene(makeTestRaster({ sclWaterRows: 10 }), squareSite)
  assert.equal(good.agreement, 1)
  assert.equal(good.quality, 'suitable')

  // 60% agreement -> limited
  const moderate = analyseScene(makeTestRaster({ sclWaterRows: 6 }), squareSite)
  assert.equal(moderate.agreement, 0.6)
  assert.equal(moderate.quality, 'limited')

  // 20% agreement (like Dhanmondi Lake Feb 2026) -> unavailable
  const severe = analyseScene(makeTestRaster({ sclWaterRows: 2 }), squareSite)
  assert.equal(severe.agreement, 0.2)
  assert.equal(severe.quality, 'unavailable')
})

test('compareObservations marks severe NDWI/SCL disagreement as not_reliable instead of reporting a bogus decrease', () => {
  // Even if an older cached observation still carries quality='limited', agreement < 0.5 flags not_reliable.
  const earlier = { waterAreaM2: 22600, uncertaintyM2: 2000, quality: 'limited', agreement: 0.67, acquiredAt: '2025-02-14T04:42:02Z' }
  const later = { waterAreaM2: 7400, uncertaintyM2: 1500, quality: 'limited', agreement: 0.20, acquiredAt: '2026-02-14T04:42:00Z' }

  const comparison = compareObservations(earlier, later, { areaHa: 11.13 })
  assert.equal(comparison.verdict, 'not_reliable')
  assert.equal(comparison.reliable, false)
  assert.ok(comparison.warnings.some((warning) => /under 50% agreement/i.test(warning)))
})

test('compareObservations still reports a reliable decrease when both scenes agree and pass quality checks', () => {
  const earlier = { waterAreaM2: 500000, uncertaintyM2: 12000, quality: 'suitable', agreement: 0.92, acquiredAt: '2025-02-14T04:42:02Z' }
  const later = { waterAreaM2: 420000, uncertaintyM2: 11000, quality: 'suitable', agreement: 0.89, acquiredAt: '2026-02-14T04:42:00Z' }

  const comparison = compareObservations(earlier, later, { areaHa: 71.12 })
  assert.equal(comparison.verdict, 'decrease')
  assert.equal(comparison.reliable, true)
  assert.deepEqual(comparison.warnings, [])
})
