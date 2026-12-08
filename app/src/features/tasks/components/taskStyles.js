import { cn } from '@/shared/utils/cn'

// Buttons in the task panel are 44px tall on phones, where field coordinators use them, and compact from sm up.
const BUTTON = 'inline-flex h-11 shrink-0 items-center justify-center gap-1.5 rounded-lg px-4 text-sm font-semibold transition-colors disabled:pointer-events-none disabled:opacity-50 sm:h-9 sm:px-3.5 sm:text-xs'

const VARIANTS = {
  primary: 'bg-brand-700 text-white hover:bg-brand-800',
  secondary: 'border border-slate-200 bg-white text-slate-700 hover:border-slate-300 hover:bg-slate-50',
  quiet: 'text-slate-600 hover:bg-slate-100 hover:text-slate-900',
  danger: 'text-rose-700 hover:bg-rose-50',
  dangerSolid: 'bg-rose-600 text-white hover:bg-rose-700',
}

export const taskButton = (variant = 'primary', className) => cn(BUTTON, VARIANTS[variant], className)

/** Text inputs: 16px on phones so the browser does not zoom in, smaller from sm up. */
export const taskField = 'w-full rounded-lg border border-slate-200 bg-white px-3 text-base text-slate-700 outline-none placeholder:text-slate-400 focus:border-brand-400 sm:text-xs'

export const taskLabel = 'mb-1.5 block text-xs font-medium text-slate-600'
