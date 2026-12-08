/** Waste severity from the AI photo check, with the follow-up each level calls for. `rank` orders them, worst highest. */
export const SEVERITY = {
  low: { label: 'Low', rank: 1, recommendation: 'Monitor the spot and include it in the next routine field visit.' },
  medium: { label: 'Medium', rank: 2, recommendation: 'Verify on site and plan a cleanup in the next field round.' },
  high: { label: 'High', rank: 3, recommendation: 'Create a cleanup task within 7 days and alert the site coordinator.' },
}

/** Where a box sits in the photo, in words, for the PDF. */
export function describePosition({ x, y, w, h }) {
  const cx = x + w / 2
  const cy = y + h / 2
  const vertical = cy < 0.36 ? 'upper' : cy > 0.64 ? 'lower' : 'middle'
  const horizontal = cx < 0.36 ? 'left' : cx > 0.64 ? 'right' : 'centre'
  return vertical === 'middle' && horizontal === 'centre' ? 'centre' : `${vertical} ${horizontal}`
}
