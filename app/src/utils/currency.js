export function formatBdt(value) {
  const amount = Number(value) || 0
  const sign = amount < 0 ? '−' : ''
  return `${sign}৳${Math.abs(Math.round(amount)).toLocaleString('en-US')}`
}
