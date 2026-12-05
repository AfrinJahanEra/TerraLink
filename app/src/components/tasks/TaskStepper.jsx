import { cn } from '../../utils/cn'

const STEPS = [
  ['open', 'Open'],
  ['in_progress', 'In progress'],
  ['awaiting_verification', 'Awaiting verification'],
  ['completed', 'Completed'],
]

/**
 * Where the task is in its workflow, as a ruled strip: a filled rule for stages passed, a lake-teal
 * rule and bold label for the current stage, a pale rule for what is still ahead.
 */
export function TaskStepper({ status, className }) {
  // Blocked work sits at the in-progress stage; cancelled work is shown by its banner instead.
  const index = STEPS.findIndex(([id]) => id === (status === 'blocked' ? 'in_progress' : status))
  const live = status !== 'cancelled'
  return (
    <ol className={cn('grid grid-cols-4 gap-2', className)} aria-label="Task stages">
      {STEPS.map(([id, label], position) => {
        const passed = live && index > position
        const current = live && index === position
        return (
          <li key={id} aria-current={current ? 'step' : undefined}>
            <span className={cn('block h-1', current ? 'bg-brand-600' : passed ? 'bg-slate-900' : 'bg-slate-200')} />
            <span className={cn('mt-1.5 block text-[13px] leading-4', current ? 'font-semibold text-slate-900' : passed ? 'text-slate-700' : 'text-slate-500')}>
              <span className="font-mono text-[12px]">{position + 1} </span>{label}{status === 'blocked' && id === 'in_progress' ? ' · blocked' : ''}
            </span>
          </li>
        )
      })}
    </ol>
  )
}
