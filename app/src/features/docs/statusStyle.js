/** How each service state looks, shared by the status block, the header and the architecture map. */
export const STATE_STYLE = {
  checking: { dot: 'bg-slate-300 animate-pulse', text: 'text-slate-500', label: 'Checking' },
  up: { dot: 'bg-emerald-500', text: 'text-emerald-700', label: 'Up' },
  slow: { dot: 'bg-amber-500', text: 'text-amber-700', label: 'Slow' },
  down: { dot: 'bg-rose-500', text: 'text-rose-700', label: 'Down' },
  off: { dot: 'bg-slate-300', text: 'text-slate-500', label: 'Not connected' },
}
