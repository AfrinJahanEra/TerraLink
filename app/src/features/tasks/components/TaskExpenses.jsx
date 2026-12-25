import { useState } from 'react'
import { approvedTopUpAmount, taskBudget } from '@/domain/budget'
import { cn } from '@/shared/utils/cn'
import { formatBdt } from '@/shared/utils/currency'
import { formatShortDate } from '@/shared/utils/dates'
import { Lightbox } from '@/shared/components/Lightbox'
import { ExpenseRow } from '@/features/budget/ExpenseRow'
import { TaskSection } from './TaskSection'
import { taskButton, taskField, taskLabel } from './taskStyles'

const smallButton = 'h-8 rounded-lg px-2.5 text-xs font-semibold transition-colors'

/**
 * The task's money: how much of the budget is spent, then every expense. Expenses within the budget are accepted at once;
 * one that goes over carries a request for extra budget that the manager approves or rejects here.
 */
export function TaskExpenses({ task, expenses, canAdd, canReview, canAddBudget = false, onAdd, onReview, onAddBudget, simple = false }) {
  const [lightbox, setLightbox] = useState('')
  const [adding, setAdding] = useState(false)
  const [extra, setExtra] = useState({ amount: '', reason: '', error: '' })
  const own = expenses.filter((expense) => expense.taskId === task.id).sort((a, b) => b.date.localeCompare(a.date))
  const budget = taskBudget(task)
  const spent = Number(task.actualCost || 0)
  const variance = spent - budget
  const used = budget ? Math.min(100, Math.round((spent / budget) * 100)) : spent ? 100 : 0
  const requested = own.filter((expense) => expense.approvalStatus === 'pending' && expense.topUp).reduce((sum, expense) => sum + Number(expense.topUp.amount || 0), 0)
  const topUps = task.budgetTopUps ?? []

  function addBudget(event) {
    event.preventDefault()
    try {
      onAddBudget(Number(extra.amount), extra.reason)
      setAdding(false)
      setExtra({ amount: '', reason: '', error: '' })
    } catch (error) {
      setExtra((current) => ({ ...current, error: error instanceof Error ? error.message : 'The budget could not be added.' }))
    }
  }

  const actions = (canAddBudget && onAddBudget) || canAdd ? (
    <div className="flex items-center gap-1">
      {canAddBudget && onAddBudget && <button type="button" onClick={() => setAdding((value) => !value)} className={cn(smallButton, 'text-slate-600 hover:bg-slate-100 hover:text-slate-900')}>Add budget</button>}
      {canAdd && <button type="button" onClick={onAdd} className={cn(smallButton, 'text-slate-600 hover:bg-slate-100 hover:text-slate-900')}>Add expense</button>}
    </div>
  ) : null

  return (
    <TaskSection title="Costs" action={actions}>
      {adding && (
        <form onSubmit={addBudget} className="mb-4 grid gap-3 rounded-xl bg-slate-50 p-4 sm:grid-cols-[8rem_minmax(0,1fr)]">
          <label className="block"><span className={taskLabel}>Amount (৳)</span><input type="number" min="1" step="1" value={extra.amount} onChange={(event) => setExtra({ ...extra, amount: event.target.value, error: '' })} autoFocus className={cn(taskField, 'h-11 sm:h-10')} /></label>
          <label className="block"><span className={taskLabel}>Note <span className="text-slate-400">(optional)</span></span><input value={extra.reason} onChange={(event) => setExtra({ ...extra, reason: event.target.value })} className={cn(taskField, 'h-11 sm:h-10')} /></label>
          {extra.error && <p role="alert" className="text-[11px] font-medium text-rose-600 sm:col-span-2">{extra.error}</p>}
          <div className="flex gap-2 sm:col-span-2">
            <button type="submit" className={taskButton('primary')}>Add</button>
            <button type="button" onClick={() => { setAdding(false); setExtra({ amount: '', reason: '', error: '' }) }} className={taskButton('quiet')}>Cancel</button>
          </div>
        </form>
      )}

      <div className="flex items-baseline justify-between gap-3 text-xs">
        <p className="text-slate-500"><strong className="text-sm font-semibold tabular-nums text-slate-900">{formatBdt(spent)}</strong> of {budget ? formatBdt(budget) : 'no budget'} spent</p>
        {budget > 0 && <p className={cn('tabular-nums', variance > 0 ? 'font-semibold text-rose-700' : 'text-slate-500')}>{variance > 0 ? `${formatBdt(variance)} over` : `${formatBdt(-variance)} left`}</p>}
      </div>
      <div className="mt-2 h-1.5 overflow-hidden rounded-full bg-slate-100"><div className={cn('h-full rounded-full', variance > 0 ? 'bg-rose-600' : 'bg-brand-700')} style={{ width: `${used}%` }} /></div>
      {requested > 0 && <p className="mt-2 text-xs font-medium text-amber-700">{formatBdt(requested)} extra requested</p>}

      {own.length > 0 && (
        <ul className="mt-2 divide-y divide-slate-100">
          {own.map((expense) => {
            const extra = expense.approvalStatus === 'pending' && expense.topUp ? approvedTopUpAmount(task, expense) : 0
            return (
              <ExpenseRow
                key={expense.id}
                expense={expense}
                approveLabel={extra > 0 ? `Approve + ${formatBdt(extra)}` : undefined}
                showAuthor={!simple}
                canReview={canReview}
                onReview={onReview}
                onOpenPhoto={setLightbox}
                className="py-3"
              />
            )
          })}
        </ul>
      )}

      {topUps.length > 0 && (
        <ul className="mt-2 space-y-1 text-[11px] text-slate-500">
          {topUps.map((item) => <li key={`${item.expenseId}-${item.at}`}>+{formatBdt(item.amount)} budget · {item.approvedBy} · {formatShortDate(item.at)}{item.reason ? ` · ${item.reason}` : ''}</li>)}
        </ul>
      )}
      {lightbox && <Lightbox url={lightbox} onClose={() => setLightbox('')} />}
    </TaskSection>
  )
}
