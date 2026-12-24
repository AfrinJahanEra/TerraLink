import { CalendarDays, FileText, LoaderCircle, ReceiptText, Save, Send, TriangleAlert, X } from 'lucide-react'
import { useEffect, useState } from 'react'
import { EXPENSE_CATEGORIES } from '@/domain/expenses'
import { useApp } from '@/store/useApp'
import { storePhotos } from '@/shared/services/photoStore'
import { availableTaskBudget, taskBudget } from '@/domain/budget'
import { formatBdt } from '@/shared/utils/currency'
import { todayInDhaka } from '@/shared/utils/dates'
import { Button } from '@/shared/components/Button'
import { PhotoPicker } from '@/shared/components/PhotoPicker'
import { executeExpenseSubmission, initialExpenseFormState, validateExpenseSubmission } from './expenseSubmission'

const inputClass = 'mt-1.5 h-10 w-full rounded-lg border border-slate-200 bg-white px-3 text-xs text-slate-700 outline-none focus:border-brand-400 disabled:bg-slate-50 disabled:text-slate-400'

/** Records one expense against an open task. `lockTask` fixes the task when the form is opened from that task. */
export function ExpenseFormModal({ open, ...props }) {
  // Mounted only while open, so every opening starts with a clean form: no old values or half-finished save.
  return open ? <ExpenseForm {...props} /> : null
}

function ExpenseForm({ tasks, initialTaskId, lockTask = false, onClose, onCreate }) {
  const { role } = useApp()
  const openTasks = tasks.filter((task) => task.status !== 'completed' && task.status !== 'cancelled')
  const [form, setForm] = useState(() => initialExpenseFormState({ openTasks, initialTaskId, today: todayInDhaka() }))
  const [error, setError] = useState('')
  const [saving, setSaving] = useState(false)
  const { date, amount, category, description, taskId, receiptNote, receipt, topUpAmount, topUpReason } = form
  const isManager = role?.id === 'manager'
  const selected = openTasks.find((task) => task.id === taskId)
  const budget = selected ? taskBudget(selected) : 0
  const spent = Number(selected?.actualCost ?? 0)
  const pendingReserved = Number(selected?.pendingReserved ?? 0)
  const remaining = budget - spent
  const available = selected ? availableTaskBudget(selected) : 0
  const over = selected && Number(amount) > 0 ? Math.max(0, Number(amount) - available) : 0
  // A field coordinator going over the money given must ask for at least the difference.
  const needsTopUp = !isManager && over > 0
  const requested = Number(topUpAmount || over)

  const setField = (key) => (value) => setForm((current) => ({ ...current, [key]: value }))

  function resetForm() {
    setForm((current) => {
      current.receipt.forEach((item) => { if (item?.url) URL.revokeObjectURL(item.url) })
      return initialExpenseFormState({ openTasks, initialTaskId, today: todayInDhaka() })
    })
  }

  useEffect(() => {
    const onKeyDown = (event) => {
      if (event.key === 'Escape') onClose()
    }
    window.addEventListener('keydown', onKeyDown)
    return () => window.removeEventListener('keydown', onKeyDown)
  }, [onClose])

  async function submit(event) {
    event.preventDefault()
    const today = todayInDhaka()
    const check = validateExpenseSubmission({
      openTasks, taskId, date, today, isManager, receipt, needsTopUp, requested, over, topUpReason, formatBdt,
    })
    if (check.error) return setError(check.error)

    await executeExpenseSubmission({
      saving,
      setSaving,
      setError,
      buildPayload: async () => {
        const receiptPhotos = receipt.length ? await storePhotos(receipt.map((item) => item.file), 'receipt') : []
        return {
          date,
          amount: Number(amount),
          category,
          description: description.trim(),
          taskId,
          siteId: check.task.siteId,
          receiptNote: receiptNote.trim(),
          receiptPhotos,
          ...(needsTopUp ? { topUp: { amount: requested, reason: topUpReason.trim() } } : {}),
        }
      },
      onCreate,
      onSuccessReset: resetForm,
    })
  }

  return (
    <div className="fixed inset-0 z-[1100] grid place-items-center bg-slate-950/45 p-4 backdrop-blur-[2px]" role="dialog" aria-modal="true" aria-labelledby="expense-modal-title">
      <button type="button" className="absolute inset-0 cursor-default" onClick={onClose} aria-label="Close expense form" />
      <section className="relative z-10 max-h-[calc(100vh-2rem)] w-full max-w-xl overflow-y-auto rounded-xl border border-slate-200 bg-white shadow-pop">
        <div className="sticky top-0 z-10 flex items-start justify-between border-b border-slate-100 bg-white px-5 py-4">
          <div className="flex items-center gap-3"><span className="grid size-9 place-items-center rounded-lg bg-slate-100 text-slate-600"><ReceiptText size={17} /></span><div><h2 id="expense-modal-title" className="text-sm font-semibold text-slate-900">Add expense</h2><p className="mt-0.5 text-xs text-slate-500">{isManager ? 'Your entries are accepted when you record them. No receipt needed.' : 'Within the task budget it is accepted at once. Above it, ask for extra budget.'}</p></div></div>
          <button type="button" onClick={onClose} aria-label="Close" className="grid size-8 place-items-center rounded-lg text-slate-500 hover:bg-slate-100"><X size={17} /></button>
        </div>

        <form onSubmit={submit} className="space-y-4 p-5">
          <label className="block"><span className="text-xs font-semibold text-slate-700">Linked task</span><select value={taskId} onChange={(event) => setField('taskId')(event.target.value)} disabled={lockTask} required className={inputClass}>{openTasks.map((task) => <option key={task.id} value={task.id}>{task.id} · {task.title}</option>)}</select></label>
          {selected && (
            <div className="space-y-1.5">
              <dl className="grid grid-cols-3 divide-x divide-slate-200 rounded-lg border border-slate-200 text-center">
                {[['Budget given', formatBdt(budget)], ['Spent', formatBdt(spent)], [remaining < 0 ? 'Over by' : 'Available', formatBdt(remaining < 0 ? Math.abs(remaining) : available)]].map(([label, value]) => (
                  <div key={label} className="px-3 py-2"><dt className="text-[10px] font-semibold uppercase tracking-[0.08em] text-slate-400">{label}</dt><dd className="mt-0.5 text-sm font-semibold tabular-nums text-slate-900">{value}</dd></div>
                ))}
              </dl>
              {!isManager && pendingReserved > 0 && (
                <p className="text-[11px] text-amber-700">{formatBdt(pendingReserved)} of the remaining budget is already reserved by a pending request.</p>
              )}
            </div>
          )}
          <div className="grid gap-4 sm:grid-cols-2">
            <label className="block"><span className="text-xs font-semibold text-slate-700">Category</span><select value={category} onChange={(event) => setField('category')(event.target.value)} className={inputClass}>{Object.entries(EXPENSE_CATEGORIES).map(([id, label]) => <option key={id} value={id}>{label}</option>)}</select></label>
            <label className="block"><span className="flex items-center gap-1.5 text-xs font-semibold text-slate-700"><CalendarDays size={14} className="text-slate-500" />Expense date</span><input type="date" value={date} onChange={(event) => setField('date')(event.target.value)} required max={todayInDhaka()} className={inputClass} /></label>
          </div>
          <div className="grid gap-4 sm:grid-cols-2">
            <label className="block"><span className="text-xs font-semibold text-slate-700">Amount (BDT)</span><input type="number" min="1" step="1" value={amount} onChange={(event) => setField('amount')(event.target.value)} required className={inputClass} /></label>
            <label className="block"><span className="text-xs font-semibold text-slate-700">Description</span><input value={description} onChange={(event) => setField('description')(event.target.value)} required placeholder="What was paid for" className={inputClass} /></label>
          </div>
          {!isManager && (
            <>
              <div>
                <span className="text-xs font-semibold text-slate-700">Receipt photo</span>
                <div className="mt-1.5 max-w-[160px]"><PhotoPicker photos={receipt} onChange={setField('receipt')} max={1} hint="One photo of the receipt" /></div>
              </div>
              <label className="block"><span className="flex items-center gap-1.5 text-xs font-semibold text-slate-700"><FileText size={14} className="text-slate-500" />Receipt note <span className="font-normal text-slate-400">(optional)</span></span><textarea value={receiptNote} onChange={(event) => setField('receiptNote')(event.target.value)} rows={2} placeholder="Receipt number or where the paper copy is kept" className="mt-1.5 w-full resize-none rounded-lg border border-slate-200 px-3 py-2.5 text-xs text-slate-700 outline-none focus:border-brand-400" /></label>
            </>
          )}
          {needsTopUp && (
            <div className="space-y-3 rounded-lg border border-slate-300 bg-slate-50 p-4">
              <p className="flex items-start gap-2 text-xs text-slate-800"><TriangleAlert size={15} className="mt-px shrink-0 text-slate-600" /><span><strong className="font-semibold">{formatBdt(over)} over the remaining budget.</strong> Request extra budget. The expense is accepted once the project manager approves it.</span></p>
              <div className="grid gap-3 sm:grid-cols-[150px_minmax(0,1fr)]">
                <label className="block"><span className="text-xs font-semibold text-slate-700">Extra budget (BDT)</span><input type="number" min={over} step="1" value={topUpAmount} onChange={(event) => setField('topUpAmount')(event.target.value)} placeholder={String(over)} className={inputClass} /></label>
                <label className="block"><span className="text-xs font-semibold text-slate-700">Why it is needed</span><input value={topUpReason} onChange={(event) => setField('topUpReason')(event.target.value)} placeholder="More waste than expected; a second truck was needed" className={inputClass} /></label>
              </div>
            </div>
          )}
          {isManager && over > 0 && <p className="text-xs text-slate-600">This takes the task {formatBdt(over)} over its budget.</p>}
          {error && <p role="alert" className="text-xs font-medium text-rose-600">{error}</p>}
          <div className="flex flex-col-reverse gap-2 border-t border-slate-100 pt-4 sm:flex-row sm:justify-end"><Button type="button" variant="secondary" onClick={onClose}>Cancel</Button><Button type="submit" disabled={saving || !openTasks.length}>{saving ? <LoaderCircle size={15} className="animate-spin" /> : needsTopUp ? <Send size={15} /> : <Save size={15} />}{needsTopUp ? 'Send for approval' : 'Record expense'}</Button></div>
        </form>
      </section>
    </div>
  )
}
