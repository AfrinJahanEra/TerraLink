/**
 * Google Maps directions to a point, as [lat, lng]. With `origin` the route starts there; without it Google starts
 * from the phone's own location, so the link works even when the browser was not allowed to share it.
 */
export function directionsUrl([lat, lng], origin = null) {
  const params = new URLSearchParams({ api: '1', destination: `${lat},${lng}` })
  if (origin) params.set('origin', `${origin[0]},${origin[1]}`)
  return `https://www.google.com/maps/dir/?${params}`
}

/** Straight-line distance in kilometres between two [lat, lng] points. */
export function distanceKm([lat1, lng1], [lat2, lng2]) {
  const rad = (degrees) => (degrees * Math.PI) / 180
  const a = Math.sin(rad(lat2 - lat1) / 2) ** 2 + Math.cos(rad(lat1)) * Math.cos(rad(lat2)) * Math.sin(rad(lng2 - lng1) / 2) ** 2
  return 6371 * 2 * Math.atan2(Math.sqrt(a), Math.sqrt(1 - a))
}

export function formatDistance(km) {
  return km < 1 ? `${Math.round(km * 100) * 10} m` : `${km < 10 ? km.toFixed(1) : Math.round(km)} km`
}
