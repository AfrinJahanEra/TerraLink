import { cn } from '@/shared/utils/cn'

/** The small label above a landing-page heading. `dark` is the version for sections on a photo. */
export function Eyebrow({ dark = false, children }) {
  return (
    <p
      className={cn(
        'inline-flex rounded-full border px-3.5 py-1 text-xs font-semibold uppercase tracking-[0.06em]',
        dark ? 'border-white/25 bg-white/10 text-white backdrop-blur-sm' : 'border-slate-200 bg-white text-brand-700',
      )}
    >
      {children}
    </p>
  )
}
