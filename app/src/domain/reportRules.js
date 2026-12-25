const REQUIRED = 'This field is required.'
const SEVERITY_PRIORITY = { low: 'Low', medium: 'Medium', high: 'High' }

/**
 * Only solid-waste dumping reports require the automated waste detector to confirm visible trash.
 * Water pollution, encroachment, water-level, and other concerns often have no solid waste on camera.
 */
export function categoryRequiresWaste(category) {
  return category === 'waste_dumping'
}

/** Maps a report's photo-check severity to the default task priority (defaults to Medium when unscanned). */
export function priorityForReport(report) {
  const severity = String(report?.aiAnalysis?.severity ?? '').trim().toLowerCase()
  return SEVERITY_PRIORITY[severity] ?? 'Medium'
}

/** Pure form validator for the public community report form. */
export function validateReportForm({ photos = [], category = '', observedAt = '', today = '', description = '', location = null, siteId = '' }) {
  const errors = {}
  const allScanned = photos.every((photo) => photo.analysis)
  const wasteFound = photos.some((photo) => photo.analysis?.hasWaste)

  if (!photos.length) errors.photos = REQUIRED
  else if (!allScanned) errors.photos = 'Wait a moment, your photo is still being checked.'
  else if (categoryRequiresWaste(category) && !wasteFound) errors.photos = 'No waste found in your photo. Try a closer one.'

  if (!category) errors.category = REQUIRED
  if (!observedAt) errors.observedAt = REQUIRED
  else if (today && observedAt > today) errors.observedAt = 'The date cannot be in the future.'
  if (!String(description ?? '').trim()) errors.description = REQUIRED
  else if (String(description ?? '').trim().length < 10) errors.description = 'Please write a few more words.'
  if (!location) {
    errors.location = siteId && siteId !== 'other'
      ? 'Tap the map to place the pin at the exact spot.'
      : 'Tap the map (or use "I\'m here") to place the pin where you saw the problem.'
  }

  return errors
}
