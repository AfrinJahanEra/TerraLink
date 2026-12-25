/**
 * Checks one photo for waste, whichever way this app runs. On the TerraLink server the photo is sent, kept and scanned there,
 * and the result comes back with the id the report will name. In the local demo the photo is checked in the browser: CLIP, the
 * same model that checks a cleanup, says whether it shows waste, and wasteDetection.js marks where.
 * Either way the answer has the same shape, so the scan window and the form do not care.
 */
import { detectWaste, renderAnnotated } from '@/features/community/services/wasteDetection'
import { apiMode, serverPhotos } from '@/shared/services/api'

const MODEL_WAIT_MS = 90_000

/**
 * Asks the vision model whether the photo shows waste. Its first use downloads about 89 MB, so someone saving data, or on a
 * connection too slow to finish in time, gets the quick check instead of waiting; a download that is under way carries on.
 */
async function judgeScene(file, onProgress) {
  if (navigator.connection?.saveData) throw new Error('Data saver is on.')
  const { analyzePhoto: look, loadCleanupModel, CLEANUP_MODEL, PARTLY_CLEARED } = await import('@/features/tasks/services/cleanupAi')
  let timer
  const tooSlow = new Promise((_, reject) => { timer = window.setTimeout(() => reject(new Error('The photo model took too long to load.')), MODEL_WAIT_MS) })
  try {
    await Promise.race([loadCleanupModel(onProgress), tooSlow])
    const { waste } = await look(file)
    return { waste, hasWaste: waste >= PARTLY_CLEARED, model: CLEANUP_MODEL }
  } finally {
    window.clearTimeout(timer)
  }
}

/** Resolves `{ analysis, annotatedBlob, serverId, annotatedId }`. `serverId` is null in the local demo. `onProgress` reports the model download. */
export async function analyzePhoto(file, onProgress) {
  if (!apiMode) {
    const analysis = await detectWaste(file, (photo) => judgeScene(photo, onProgress))
    return { analysis, annotatedBlob: analysis.hasWaste ? await renderAnnotated(file, analysis.detections) : null, serverId: null, annotatedId: null }
  }
  const { id, annotatedId, analysis } = await serverPhotos.scanReportPhoto(file)
  const annotatedBlob = annotatedId ? await serverPhotos.getPhoto(annotatedId) : null
  return { analysis, annotatedBlob, serverId: id, annotatedId }
}
