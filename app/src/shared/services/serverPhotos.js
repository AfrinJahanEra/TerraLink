/**
 * Photos on the TerraLink server (API mode). The browser sends a photo to the server, which checks it, keeps it and gives
 * back an id; records then carry that id, and any page that shows a photo asks the server for it by id.
 *
 * It takes the API client as an argument (no globals), so it runs in the Node tests next to it.
 */
const UUID = /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i
const TYPES = ['image/jpeg', 'image/png', 'image/webp']
export const MAX_UPLOAD_BYTES = 10 * 1024 * 1024

/** A photo the server made an id for (the local demo keeps its own ids, and satellite images use named keys). */
export const isServerPhotoId = (id) => typeof id === 'string' && UUID.test(id)

/**
 * @param {object} options
 * @param {object} options.api the client from createApiClient
 * @param {() => boolean} options.isSignedIn
 * @param {(file: Blob) => Promise<Blob>} [options.shrink] makes a file small enough to send (a phone's 14 MB original)
 */
export function createServerPhotos({ api, isSignedIn, shrink = async (file) => file }) {
  const opened = new Map() // id -> Promise<Blob | null>, so a photo shown in three places is fetched once

  /** The file as the server will take it: the original when it is an allowed type and small enough (it keeps the position it was taken at). */
  async function ready(file) {
    return TYPES.includes(file.type) && file.size <= MAX_UPLOAD_BYTES ? file : shrink(file)
  }

  return {
    /** Sends a resident's photo to be checked for waste. Resolves `{ id, annotatedId, analysis }`. `staff` is for a manager entering a report. */
    async scanReportPhoto(file, { staff = false } = {}) {
      const saved = await api.upload(staff ? '/reports/photos' : '/public/reports/photos', 'photo', await ready(file))
      return { id: saved.media_id, annotatedId: saved.annotated_media_id, analysis: saved.analysis }
    },

    /** Sends proof of work, a receipt or a lake's baseline photo. Resolves the new photo's id. */
    async uploadPhoto(file, kind) {
      return (await api.upload('/media', 'file', await ready(file), { kind })).id
    },

    /** The photo as a Blob; null when there is none or it is not this person's to open. Network failures throw. */
    getPhoto(id) {
      if (!opened.has(id)) {
        const loading = (async () => {
          try {
            if (!isSignedIn()) return await api.blob(`/public/media/${id}`)
            // A staff member's own proof and receipts, else (report photos are public) the public copy.
            return await api.blob(`/media/${id}`).catch((error) => {
              if (error?.status === 403 || error?.status === 404) return api.blob(`/public/media/${id}`)
              throw error
            })
          } catch (error) {
            if (error?.status === 403 || error?.status === 404) return null
            throw error
          }
        })()
        opened.set(id, loading)
        loading.catch(() => opened.delete(id)) // a failed fetch is tried again next time; a "not there" answer is kept
      }
      return opened.get(id)
    },
  }
}
