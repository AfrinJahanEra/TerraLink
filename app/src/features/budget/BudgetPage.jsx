import { useMemo, useState } from 'react'
import { BudgetAllocationModal } from '@/features/budget/components/BudgetAllocationModal'
import { LakeReceipt } from '@/features/budget/components/LakeReceipt'
import { RequestTicket } from '@/features/budget/components/RequestTicket'
import { Lightbox } from '@/shared/components/Lightbox'
import { Toast } from '@/shared/components/Toast'
import { useApp } from '@/store/useApp'
import { useNotice } from '@/shared/hooks/useNotice'
import { buildSiteBudgetRows, calculateBudgetSummary } from '@/domain/budget'
import { cn } from '@/shared/utils/cn'
import { formatBdt } from '@/shared/utils/currency'

const newestFirst = (a, b) => b.date.localeCompare(a.date) || b.id.localeCompare(a.id)

/**
 * Money per lake. Each lake has a budget. When the field team needs money they send a request; the manager approves or
 * rejects it, and an approved one goes on the lake's receipt and into the total expense.
 */
export function BudgetPage() {
  const { can, sites, tasks, expenses, siteBudgets, setSiteBudget, reviewExpense } = useApp()
  const canReview = can('expenses.approve')
  const canPlan = can('budget.edit')
  const [editing, setEditing] = useState(null)
  const [photo, setPhoto] = useState('')
  const [notice, showNotice, noticeTone] = useNotice(3500)

  const lakes = useMemo(() => buildSiteBudgetRows(sites, tasks, siteBudgets, expenses), [expenses, siteBudgets, sites, tasks])
  const summary = useMemo(() => calculateBudgetSummary(lakes, tasks), [lakes, tasks])
  const lakeById = new Map(lakes.map((lake) => [lake.id, lake]))

  // A payment belongs to the lake of its task, or to the lake it names when it has no task.
  const { requests, paidByLake } = useMemo(() => {
    const taskLake = new Map(tasks.map((task) => [task.id, task.siteId]))
    const paid = new Map()
    const waiting = []
    for (const expense of [...expenses].sort(newestFirst)) {
      const lakeId = taskLake.get(expense.taskId) ?? expense.siteId
      if (expense.approvalStatus === 'pending') waiting.push({ expense, lakeId })
      if (expense.approvalStatus === 'approved') paid.set(lakeId, [...(paid.get(lakeId) ?? []), expense])
    }
    return { requests: waiting, paidByLake: paid }
  }, [expenses, tasks])

  async function review(expenseId, decision, note) {
    try {
      const expense = expenses.find((item) => item.id === expenseId)
      const lake = lakeById.get(expense?.siteId)
      await reviewExpense(expenseId, decision, note)
      if (decision !== 'approved') showNotice('Request rejected.')
      else {
        const short = lake ? Math.max(0, Number(expense.amount || 0) - lake.remaining) : 0
        showNotice(`${formatBdt(expense.amount)} given to ${lake?.name ?? 'the lake'}${short ? `, and its budget raised by ${formatBdt(short)}` : ''}.`)
      }
    } catch (error) {
      showNotice(error instanceof Error ? error.message : 'The request could not be reviewed.', 'error')
    }
  }

  async function saveBudget(amount) {
    try {
      await setSiteBudget(editing.id, amount)
      showNotice(`${editing.name} budget set to ${formatBdt(amount)}.`)
      setEditing(null)
    } catch (error) {
      showNotice(error instanceof Error ? error.message : 'The budget could not be saved.', 'error')
    }
  }

  const over = summary.remaining < 0
  const used = summary.total ? Math.min(100, (summary.spent / summary.total) * 100) : 0

  return (
    <div className="animate-fade-in space-y-9 pb-10">
      <section aria-label="Total expense">
        <div className="flex flex-wrap items-end justify-between gap-x-6 gap-y-1">
          <div>
            <p className="text-xs font-semibold text-slate-500">Total expense</p>
            <p className="mt-1 text-3xl font-semibold tracking-tight tabular-nums text-slate-900">{formatBdt(summary.spent)}</p>
          </div>
          <p className="text-[13px] text-slate-500">
            of <span className="font-semibold tabular-nums text-slate-800">{formatBdt(summary.total)}</span> budget · <span className={cn('font-semibold tabular-nums', over ? 'text-rose-700' : 'text-slate-800')}>{formatBdt(Math.abs(summary.remaining))}</span> {over ? 'over' : 'left'}
          </p>
        </div>
        <div className="mt-3 h-1.5 overflow-hidden rounded-full bg-slate-200/70"><div className={cn('h-full rounded-full', over ? 'bg-rose-600' : 'bg-brand-700')} style={{ width: `${used}%` }} /></div>
      </section>

      {canReview && requests.length > 0 && (
        <section aria-label="Requests">
          <h2 className="text-sm font-semibold text-slate-900">Requests<span className="ml-1.5 font-normal tabular-nums text-slate-400">{requests.length}</span></h2>
          <ul className="mt-3 grid gap-4 lg:grid-cols-2 xl:grid-cols-3">
            {requests.map(({ expense, lakeId }) => <RequestTicket key={expense.id} expense={expense} lake={lakeById.get(lakeId)} task={tasks.find((task) => task.id === expense.taskId)} onReview={review} onOpenPhoto={setPhoto} />)}
          </ul>
        </section>
      )}

      <section aria-label="Lakes">
        <h2 className="text-sm font-semibold text-slate-900">Lakes</h2>
        <div className="mt-3 grid items-start gap-6 sm:grid-cols-2 xl:grid-cols-3">
          {lakes.map((lake) => <LakeReceipt key={lake.id} row={lake} items={paidByLake.get(lake.id) ?? []} canPlan={canPlan} onEdit={setEditing} onOpenPhoto={setPhoto} />)}
        </div>
      </section>

      <BudgetAllocationModal key={editing?.id ?? 'none'} open={Boolean(editing)} site={editing ? sites.find((site) => site.id === editing.id) : null} planned={editing?.planned} onClose={() => setEditing(null)} onSave={saveBudget} />
      {photo && <Lightbox url={photo} onClose={() => setPhoto('')} />}
      <Toast message={notice} tone={noticeTone} />
    </div>
  )
}
