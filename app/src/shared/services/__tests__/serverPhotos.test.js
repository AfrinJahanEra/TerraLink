import assert from 'node:assert/strict'
import { test } from 'node:test'
import { createServerPhotos, isServerPhotoId, MAX_UPLOAD_BYTES } from '../serverPhotos.js'

const ID = '3f2b8c1e-5d7a-4c9e-9b1a-0a1b2c3d4e5f'
const refusal = (status) => Object.assign(new Error('no'), { status })

function photos({ signedIn = true, uploads = [], blobs = {}, shrink } = {}) {
  const calls = []
  const api = {
    upload: async (path, field, file, fields) => { calls.push({ kind: 'upload', path, field, file, fields }); return uploads.shift() },
    blob: async (path) => {
      calls.push({ kind: 'blob', path })
      const answer = blobs[path]
      if (answer instanceof Error) throw answer
      return answer
    },
  }
  return { calls, photos: createServerPhotos({ api, isSignedIn: () => signedIn, shrink }) }
}

test('only ids the server made count as server photos', () => {
  assert.equal(isServerPhotoId(ID), true)
  for (const other of ['photo-1700000000-0', 'obs-cache-rgb', '', null, undefined, 42]) assert.equal(isServerPhotoId(other), false)
})

test('a resident\'s photo is scanned through the public endpoint and a manager\'s through the staff one', async () => {
  const saved = { media_id: ID, annotated_media_id: null, analysis: { hasWaste: false } }
  const { photos: resident, calls } = photos({ uploads: [saved] })
  const file = new Blob(['x'], { type: 'image/jpeg' })
  assert.deepEqual(await resident.scanReportPhoto(file), { id: ID, annotatedId: null, analysis: { hasWaste: false } })
  assert.equal(calls[0].path, '/public/reports/photos')
  assert.equal(calls[0].field, 'photo')
  const staff = photos({ uploads: [saved] })
  await staff.photos.scanReportPhoto(file, { staff: true })
  assert.equal(staff.calls[0].path, '/reports/photos')
})

test('proof, receipts and baselines go to /media with their kind, and resolve the new id', async () => {
  const { photos: sent, calls } = photos({ uploads: [{ id: ID }] })
  assert.equal(await sent.uploadPhoto(new Blob(['x'], { type: 'image/png' }), 'receipt'), ID)
  assert.deepEqual([calls[0].path, calls[0].field, calls[0].fields], ['/media', 'file', { kind: 'receipt' }])
})

test('an allowed small file goes up as it is; a file of another type or over 10 MB is shrunk first', async () => {
  const shrunk = new Blob(['small'], { type: 'image/jpeg' })
  const seen = []
  const { photos: sent, calls } = photos({ uploads: [{ id: 'a' }, { id: 'b' }, { id: 'c' }], shrink: async (file) => { seen.push(file); return shrunk } })
  const original = new Blob(['x'], { type: 'image/jpeg' })
  await sent.uploadPhoto(original, 'completion')
  assert.equal(calls[0].file, original)
  await sent.uploadPhoto(new Blob(['x'], { type: 'image/heic' }), 'completion')
  assert.equal(calls[1].file, shrunk)
  const huge = { type: 'image/jpeg', size: MAX_UPLOAD_BYTES + 1 }
  await sent.uploadPhoto(huge, 'completion')
  assert.equal(calls[2].file, shrunk)
  assert.equal(seen.length, 2)
})

test('a signed-in person opens a photo through the staff endpoint, a visitor through the public one', async () => {
  const bytes = new Blob(['jpeg'])
  const staff = photos({ blobs: { [`/media/${ID}`]: bytes } })
  assert.equal(await staff.photos.getPhoto(ID), bytes)
  assert.deepEqual(staff.calls.map((call) => call.path), [`/media/${ID}`])
  const visitor = photos({ signedIn: false, blobs: { [`/public/media/${ID}`]: bytes } })
  assert.equal(await visitor.photos.getPhoto(ID), bytes)
  assert.deepEqual(visitor.calls.map((call) => call.path), [`/public/media/${ID}`])
})

test('a coordinator asking for a report photo outside their own work is given the public copy', async () => {
  const bytes = new Blob(['jpeg'])
  const { photos: opened, calls } = photos({ blobs: { [`/media/${ID}`]: refusal(403), [`/public/media/${ID}`]: bytes } })
  assert.equal(await opened.getPhoto(ID), bytes)
  assert.deepEqual(calls.map((call) => call.path), [`/media/${ID}`, `/public/media/${ID}`])
})

test('a photo nobody may open is missing, not an error', async () => {
  const { photos: opened } = photos({ blobs: { [`/media/${ID}`]: refusal(403), [`/public/media/${ID}`]: refusal(404) } })
  assert.equal(await opened.getPhoto(ID), null)
})

test('a photo shown in several places is fetched once, but a failed fetch is tried again', async () => {
  const bytes = new Blob(['jpeg'])
  const { photos: opened, calls } = photos({ blobs: { [`/media/${ID}`]: bytes } })
  await Promise.all([opened.getPhoto(ID), opened.getPhoto(ID), opened.getPhoto(ID)])
  assert.equal(calls.length, 1)

  const flaky = photos({ blobs: { [`/media/${ID}`]: Object.assign(new Error('network'), { status: 0 }) } })
  await assert.rejects(flaky.photos.getPhoto(ID), /network/)
  await assert.rejects(flaky.photos.getPhoto(ID), /network/)
  assert.equal(flaky.calls.length, 2)
})
