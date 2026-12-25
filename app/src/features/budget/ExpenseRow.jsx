import { useState } from 'react'
import { Link } from 'react-router-dom'
import { EXPENSE_APPROVAL, EXPENSE_CATEGORIES } from '@/domain/expenses'
import { shownTopUp } from '@/domain/budget'
import { cn } from '@/shared/utils/cn'
import { formatBdt } from '@/shared/utils/currency'
import { formatShortDate } from '@/shared/utils/dates'
import { PhotoImage } from '@/shared/components/PhotoImage'

const Dot = () => <span aria-hidden="true" className="text-slate-300">·</span>

/** How an expense stands: accepted within the budget, approved, waiting (for extra budget), or rejected. */
function statusLabel(expense) {
  if (expense.approvalStatus === 'pending') return expense.topUp ? 'Needs extra budget' : EXPENSE_APPROVAL.pending.label
  if (expense.approvalStatus === 'approved' && expense.autoApproved) return 'Within budget'
  return (EXPENSE_APPROVAL[expense.approvalStatus] ?? EXPENSE_APPROVAL.approved).label
}

function Meta({ expense, site, task, showDate, showAuthor }) {
  const parts = [
    showDate && <span key="date">{formatShortDate(expense.date)}</span>,
    <span key="category">{EXPENSE_CATEGORIES[expense.category] ?? 'Other'}</span>,
    site && <span key="site">{site.name}</span>,
    task && <Link key="task" to={`/tasks?task=${task.id}`} className="font-medium text-slate-600 hover:text-slate-900">{task.id}</Link>,
    showAuthor && <span key="author">{expense.createdBy}</span>,
  ].filter(Boolean)
  return (
    <p className="mt-0.5 flex flex-wrap items-center gap-x-1.5 text-xs text-slate-500">
      {parts.flatMap((part, index) => (index ? [<Dot key={`dot-${index}`} />, part] : [part]))}
    </p>
  )
}

/** Approve, or Reject with a reason of at least five characters. `large` gives phone-sized buttons. */
export function ReviewButtons({ expense, onReview, approveLabel, large = false }) {
  const [rejecting, setRejecting] = useState(false)
  const [reason, setReason] = useState('')
  const button = cn('shrink-0 rounded-lg text-xs font-semibold transition-colors', large ? 'h-11 px-4 sm:h-9' : 'h-8 px-3')
  const topUp = expense.topUp

  if (rejecting) {
    return (
      <div className={cn('flex flex-wrap items-center gap-1.5', large ? 'mt-3' : 'mt-2')}>
        <input value={reason} onChange={(event) => setReason(event.target.value)} placeholder="Reason" aria-label="Reason for rejecting" autoFocus className={cn('min-w-0 flex-1 rounded-lg border border-slate-200 bg-white px-2.5 text-base text-slate-700 outline-none focus:border-brand-400 sm:text-xs', large ? 'h-11 sm:h-9' : 'h-8 sm:max-w-xs')} />
        <button type="button" disabled={reason.trim().length < 5} onClick={() => onReview(expense.id, 'rejected', reason.trim())} className={cn(button, 'bg-brand-700 text-white hover:bg-brand-800 disabled:opacity-40')}>Reject</button>
        <button type="button" onClick={() => { setRejecting(false); setReason('') }} className={cn(button, 'text-slate-500 hover:bg-slate-100')}>Cancel</button>
      </div>
    )
  }
  return (
    <div className={cn('flex gap-1.5', large ? 'mt-3' : 'mt-2')}>
      <button type="button" onClick={() => onReview(expense.id, 'approved')} className={cn(button, 'bg-brand-700 text-white hover:bg-brand-800', large && 'flex-1 sm:flex-none')}>{approveLabel ?? (topUp ? `Approve + ${formatBdt(topUp.amount)}` : 'Approve')}</button>
      <button type="button" onClick={() => setRejecting(true)} className={cn(button, 'border border-slate-200 text-slate-600 hover:bg-slate-50')}>Reject</button>
    </div>
  )
}

/**
 * One expense as a row: what it was for, the amount and its state. A pending one gets Approve and Reject when `canReview`.
 * Pass `site` and `task` to show where it was spent.
 */
export function ExpenseRow({ expense, site, task, approveLabel, showDate = true, showAuthor = true, canReview = false, onReview, onOpenPhoto, className }) {
  const photo = expense.receiptPhotos?.[0]
  const pending = expense.approvalStatus === 'pending'
  const topUp = expense.topUp

  return (
    <li className={cn('flex items-start gap-3', className)}>
      {photo && <span className="block size-10 shrink-0 overflow-hidden rounded-md bg-slate-100"><PhotoImage photoId={photo.id} alt="Receipt" onClick={onOpenPhoto} /></span>}
      <div className="min-w-0 flex-1">
        <p className="text-[13px] font-semibold leading-5 text-slate-900">{expense.description}</p>
        <Meta expense={expense} site={site} task={task} showDate={showDate} showAuthor={showAuthor} />
        {topUp && <p className="mt-1 text-xs text-slate-600">{pending ? 'Asks for' : expense.approvalStatus === 'approved' ? 'Got' : 'Was refused'} {formatBdt(shownTopUp(expense))} more{topUp.reason ? ` · ${topUp.reason}` : ''}</p>}
        {expense.reviewNote && !expense.autoApproved && <p className="mt-1 text-xs text-slate-500">{expense.reviewedBy}: {expense.reviewNote}</p>}
        {canReview && pending && <ReviewButtons expense={expense} approveLabel={approveLabel} onReview={onReview} />}
      </div>
      <div className="shrink-0 text-right">
        <p className="text-[13px] font-semibold tabular-nums text-slate-900">{formatBdt(expense.amount)}</p>
        <p className={cn('mt-0.5 text-xs', pending ? 'font-semibold text-amber-700' : expense.approvalStatus === 'rejected' ? 'text-slate-400 line-through' : 'text-slate-500')}>{statusLabel(expense)}</p>
      </div>
    </li>
  )
}
