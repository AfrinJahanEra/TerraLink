import { cn } from '../../utils/cn'

/*
 * Status is shape plus word, never colour alone:
 * square = a problem, half circle = needs a decision, disc = settled or moving, ring = no signal.
 */
const MARKS = {
  rose: { shape: 'square', colour: '#a13419' },
  amber: { shape: 'half', colour: '#8f4f00' },
  brand: { shape: 'disc', colour: '#0e5a5c' },
  emerald: { shape: 'disc', colour: '#2f6b3a' },
  brandSoft: { shape: 'half', colour: '#1f7274' },
  brandDeep: { shape: 'disc', colour: '#2f6b3a' },
  sky: { shape: 'disc', colour: '#1f7274' },
  violet: { shape: 'ring', colour: '#56625f' },
  neutral: { shape: 'ring', colour: '#56625f' },
  slate: null,
}

function Mark({ shape, colour }) {
  return (
    <svg width="12" height="12" viewBox="0 0 14 14" aria-hidden="true" className="shrink-0">
      {shape === 'square' && <rect x="1" y="1" width="12" height="12" fill={colour} />}
      {shape === 'disc' && <circle cx="7" cy="7" r="6" fill={colour} />}
      {shape === 'ring' && <circle cx="7" cy="7" r="5.2" fill="none" stroke={colour} strokeWidth="1.6" />}
      {shape === 'half' && (
        <>
          <circle cx="7" cy="7" r="6" fill="none" stroke={colour} strokeWidth="1.6" />
          <path d="M7 1a6 6 0 010 12z" fill={colour} />
        </>
      )}
    </svg>
  )
}

export function Badge({ tone = 'slate', children, className }) {
  const mark = MARKS[tone]
  return (
    <span className={cn('inline-flex items-center gap-1.5 text-[13px] font-semibold text-slate-800', className)}>
      {mark && <Mark {...mark} />}
      {children}
    </span>
  )
}
