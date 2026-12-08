import { cn } from '@/shared/utils/cn'

/** One part of the task panel: a short plain heading, an optional action on its right, then the content. */
export function TaskSection({ title, action, children, className }) {
  return (
    <section aria-label={title} className={cn('mt-8', className)}>
      <div className="flex min-h-8 items-center justify-between gap-3">
        <h3 className="text-xs font-semibold text-slate-900">{title}</h3>
        {action}
      </div>
      <div className="mt-2">{children}</div>
    </section>
  )
}
