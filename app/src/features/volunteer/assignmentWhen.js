/**
 * "Saturday 2 January 2027, 9:00 am · at the north gate" for an assignment, or "" when the manager gave neither. The time is shown
 * in Dhaka whatever the browser's own zone, because the lake is there.
 */
export function describeWhen(startsAt, place) {
  const parts = []
  if (startsAt) {
    const when = new Date(startsAt)
    if (!Number.isNaN(when.getTime())) {
      parts.push(new Intl.DateTimeFormat('en-GB', { weekday: 'long', day: 'numeric', month: 'long', year: 'numeric', hour: 'numeric', minute: '2-digit', hour12: true, timeZone: 'Asia/Dhaka' }).format(when).replace(' at ', ', '))
    }
  }
  if (place) parts.push(`at ${place}`)
  return parts.join(' · ')
}
