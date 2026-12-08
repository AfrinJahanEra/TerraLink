import { cn } from '@/shared/utils/cn'

// `nav` is the top bar's tabs: squarer corners rather than a pill, and a little tighter on phones so they fit one row.
const SIZE = { sm: 'h-7 px-3 text-xs rounded-full', md: 'h-8 px-3.5 text-[13px] rounded-full', nav: 'h-8 px-3 text-[13px] rounded-lg sm:h-9 sm:px-4 sm:text-[13.5px]' }

/** A row of tabs. Add a width (such as w-fit) and a gap. */
export const capsuleRow = 'flex max-w-full items-center overflow-x-auto [scrollbar-width:none]'

/**
 * One tab: plain grey text, and a pale capsule behind the open one. The capsule is a faint dark tint rather
 * than a fixed grey, so it shows on white and on the light grey page alike. No borders.
 */
export const capsule = (active, size = 'md') => cn(
  'inline-flex shrink-0 items-center justify-center gap-1.5 whitespace-nowrap font-semibold transition focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-inset focus-visible:ring-brand-400',
  SIZE[size],
  active ? 'bg-slate-900/[0.07] text-slate-950' : 'text-slate-500 hover:bg-slate-900/[0.04] hover:text-slate-900',
)
