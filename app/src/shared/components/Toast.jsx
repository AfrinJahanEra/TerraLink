import { AlertCircle, Check } from 'lucide-react'
import { cn } from '@/shared/utils/cn'

/** A short message in the corner. A failure (tone="error") is red, has its own icon and is announced at once. */
export function Toast({ message, tone = 'info', className }) {
  if (!message) return null
  const failed = tone === 'error'
  return (
    <div
      role={failed ? 'alert' : 'status'}
      className={cn(
        'fixed bottom-[calc(9rem+env(safe-area-inset-bottom))] right-5 z-[1100] flex max-w-sm items-center gap-2 rounded-lg border bg-white px-4 py-3 text-xs font-semibold shadow-pop md:bottom-20',
        failed ? 'border-rose-200 text-rose-700' : 'border-slate-200 text-slate-700',
        className,
      )}
    >
      {failed ? <AlertCircle size={15} className="shrink-0 text-rose-600" /> : <Check size={15} className="shrink-0 text-slate-600" />}
      {message}
    </div>
  )
}
