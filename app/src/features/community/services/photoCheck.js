/**
 * Checks one photo for waste, whichever way this app runs. On the TerraLink server the photo is sent, kept and scanned there,
 * and the result comes back with the id the report will name. In the local demo the prototype detector runs in the browser.
 * Either way the answer has the same shape, so the scan window and the form do not care.
 */
import { detectWaste, renderAnnotated } from '@/features/community/services/wasteDetection'
import { apiMode, serverPhotos } from '@/shared/services/api'

/** Resolves `{ analysis, annotatedBlob, serverId, annotatedId }`. `serverId` is null in the local demo. */
export async function analyzePhoto(file) {
  if (!apiMode) {
    const analysis = await detectWaste(file)
    return { analysis, annotatedBlob: analysis.hasWaste ? await renderAnnotated(file, analysis.detections) : null, serverId: null, annotatedId: null }
  }
  const { id, annotatedId, analysis } = await serverPhotos.scanReportPhoto(file)
  const annotatedBlob = annotatedId ? await serverPhotos.getPhoto(annotatedId) : null
  return { analysis, annotatedBlob, serverId: id, annotatedId }
}
