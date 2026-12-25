import { approvedTopUpAmount } from '@/domain/budget'
import { formatBdt } from '@/shared/utils/currency'
import { cn } from '@/shared/utils/cn'
import { formatShortDate } from '@/shared/utils/dates'
import { PhotoImage } from '@/shared/components/PhotoImage'
import { ReviewButtons } from '@/features/budget/ExpenseRow'

/**
 * A request for money, drawn as a ticket: the amount on the stub; what it is for, the lake, who asked and what the lake has
 * left on the body; then Approve or Reject. Approving can also raise the task's budget (the extra it asked for, or more when
 * the task has spent more since) and the lake's when it cannot cover the amount, so both are said before the click.
 */
export function RequestTicket({ expense, lake, task, onReview, onOpenPhoto }) {
  const amount = Number(expense.amount || 0)
  const after = lake ? lake.remaining - amount : 0
  const short = after < 0 ? -after : 0
  const extra = approvedTopUpAmount(task, expense)
  const asked = Number(expense.topUp?.amount || 0)
  const photo = expense.receiptPhotos?.[0]

  return (
    <li className="paper-shadow">
      <div className="ticket-cut flex min-h-full bg-white [--stub:6.5rem] sm:[--stub:8rem]">
        <div className="flex w-[var(--stub)] shrink-0 flex-col justify-center border-r-2 border-dashed border-slate-200 px-4 py-4">
          <p className="font-mono text-base font-semibold tabular-nums text-slate-900 sm:text-lg">{formatBdt(amount)}</p>
          <p className="mt-1 text-[11px] text-slate-500">{formatShortDate(expense.date)}</p>
        </div>
        <div className="min-w-0 flex-1 p-4">
          <div className="flex items-start gap-3">
            <div className="min-w-0 flex-1">
              <p className="text-[13px] font-semibold leading-5 text-slate-900">{expense.description}</p>
              <p className="mt-0.5 text-xs text-slate-500">{[lake?.name, expense.createdBy].filter(Boolean).join(' · ')}</p>
            </div>
            {photo && <span className="block size-11 shrink-0 overflow-hidden rounded-md bg-slate-100"><PhotoImage photoId={photo.id} alt="Receipt" onClick={onOpenPhoto} /></span>}
          </div>
          {expense.topUp?.reason && <p className="mt-1.5 text-xs text-slate-600">{expense.topUp.reason}</p>}
          {lake && <p className={cn('mt-1.5 text-xs', short ? 'font-semibold text-amber-700' : 'text-slate-500')}>{short ? `Lake budget short by ${formatBdt(short)}, added when you approve` : `${formatBdt(after)} left at the lake after this`}</p>}
          {extra > 0 && <p className="mt-1 text-xs text-slate-500">Approving adds {formatBdt(extra)} to the task budget{extra > asked ? `; ${formatBdt(asked)} was asked for, but the task has spent more since` : ''}</p>}
          <ReviewButtons expense={expense} onReview={onReview} approveLabel={extra > 0 ? `Approve + ${formatBdt(extra)}` : short ? `Approve + ${formatBdt(short)} budget` : 'Approve'} large />
        </div>
      </div>
    </li>
  )
}
