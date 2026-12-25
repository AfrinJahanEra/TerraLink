import assert from 'node:assert/strict'
import { test } from 'node:test'
import { classifyWasteCells, detectWaste } from '../wasteDetection.js'

function makeGrid(fill) {
  return Array.from({ length: 24 }, (_, index) => ({
    index,
    col: index % 6,
    row: Math.floor(index / 6),
    edge: fill.edge,
    clutter: fill.clutter,
    saturation: fill.saturation,
    brightness: fill.brightness,
    count: 100,
    score: fill.score,
  }))
}

function makeFakeImageDom(pixelFn) {
  const prevBitmap = globalThis.createImageBitmap
  const prevDocument = globalThis.document

  globalThis.createImageBitmap = async () => ({ width: 120, height: 80, close() {} })
  globalThis.document = {
    createElement: () => ({
      width: 0,
      height: 0,
      getContext() {
        return {
          drawImage() {},
          getImageData(_x, _y, width, height) {
            const data = new Uint8ClampedArray(width * height * 4)
            for (let y = 0; y < height; y += 1) {
              for (let x = 0; x < width; x += 1) {
                const i = (y * width + x) * 4
                const [r, g, b] = pixelFn(x, y)
                data[i] = r
                data[i + 1] = g
                data[i + 2] = b
                data[i + 3] = 255
              }
            }
            return { data }
          },
        }
      },
    }),
  }

  return () => {
    globalThis.createImageBitmap = prevBitmap
    globalThis.document = prevDocument
  }
}

test('classifyWasteCells separates calm natural scenes from cluttered waste scenes', () => {
  const clean = classifyWasteCells(makeGrid({ edge: 4, clutter: 0.1, saturation: 0.2, brightness: 0.6, score: 3 }), '2026-12-24T00:00:00.000Z')
  assert.equal(clean.hasWaste, false)
  assert.deepEqual(clean.detections, [])

  const dirty = classifyWasteCells(makeGrid({ edge: 45, clutter: 0.85, saturation: 0.5, brightness: 0.5, score: 42 }), '2026-12-24T00:00:00.000Z')
  assert.equal(dirty.hasWaste, true)
  assert.ok(dirty.detections.length >= 1)
  assert.ok(dirty.confidence >= 0.62 && dirty.confidence <= 0.97)
})

test('detectWaste ignores filenames: renaming a clean photo to holiday-waste does not trigger a positive', async () => {
  // Smooth blue-green water pixels: low edge, natural background.
  const restore = makeFakeImageDom(() => [40, 120, 130])
  try {
    const cleanName = await detectWaste({ name: 'lake-view.jpg' })
    const spoofedName = await detectWaste({ name: 'holiday-waste.jpg' })
    const garbageName = await detectWaste({ name: 'plastic-garbage-dump.png' })

    assert.equal(cleanName.hasWaste, false)
    assert.equal(spoofedName.hasWaste, false)
    assert.equal(garbageName.hasWaste, false)
    assert.equal(spoofedName.confidence, cleanName.confidence)
    assert.deepEqual(spoofedName.detections, [])
  } finally {
    restore()
  }
})

test('detectWaste ignores filenames: renaming a high-clutter waste scene to clean-lake still detects waste', async () => {
  // High-contrast non-natural checkerboard clutter across the frame.
  const restore = makeFakeImageDom((x, y) => ((x + y) % 2 === 0 ? [240, 60, 40] : [30, 20, 20]))
  try {
    const neutral = await detectWaste({ name: 'IMG_0042.jpg' })
    const spoofedClean = await detectWaste({ name: 'clean-no-waste.jpg' })
    const wasteNamed = await detectWaste({ name: 'holiday-waste.jpg' })

    assert.equal(neutral.hasWaste, true)
    assert.equal(spoofedClean.hasWaste, true)
    assert.equal(wasteNamed.hasWaste, true)
    // No filename confidence boost either.
    assert.equal(wasteNamed.confidence, neutral.confidence)
    assert.equal(spoofedClean.confidence, neutral.confidence)
  } finally {
    restore()
  }
})

const busy = () => ((x, y) => ((x + y) % 2 === 0 ? [240, 60, 40] : [30, 20, 20]))
const calm = () => (() => [40, 120, 130])

test('the model decides whether there is waste, and the texture only where', async () => {
  let restore = makeFakeImageDom(busy())
  try {
    const clean = await detectWaste({ name: 'a.jpg' }, async () => ({ waste: 0.02, hasWaste: false, model: 'CLIP' }))
    assert.equal(clean.hasWaste, false)
    assert.equal(clean.model, 'CLIP')
    assert.deepEqual(clean.detections, [])
  } finally { restore() }
  restore = makeFakeImageDom(calm())
  try {
    const waste = await detectWaste({ name: 'a.jpg' }, async () => ({ waste: 0.895, hasWaste: true, model: 'CLIP' }))
    assert.equal(waste.hasWaste, true)
    assert.equal(waste.confidence, 0.9)
    assert.ok(waste.detections.length >= 1 && waste.detections.every((item) => item.confidence <= 0.9))
  } finally { restore() }
})

test('without the model the quick check still answers, and says that it is only that', async () => {
  const restore = makeFakeImageDom(busy())
  try {
    const result = await detectWaste({ name: 'a.jpg' }, async () => { throw new Error('offline') })
    assert.equal(result.hasWaste, true)
    assert.match(result.model, /prototype/)
    assert.match(result.summary, /could not be loaded/)
  } finally { restore() }
})
