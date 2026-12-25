import { CalendarPlus, Check, ClipboardPlus, ShieldCheck, Undo2 } from 'lucide-react'
import { useState } from 'react'
import { SITE_STATUS } from '@/domain/status'
import { Button } from '@/shared/components/Button'
import { cn } from '@/shared/utils/cn'

const decisionOptions = ['needs_review', 'confirmed', 'inconclusive']

export function DecisionPanel({ site, existingDecision, onSave, onRevoke, onCreateTask, onScheduleVisit }) {
  const savedStatus = existingDecision?.status ?? site.status
  const initialStatus = decisionOptions.includes(savedStatus) ? savedStatus : 'needs_review'
  const [status, setStatus] = useState(initialStatus)
  const [explanation, setExplanation] = useState(existingDecision?.note ?? '')
  const [saved, setSaved] = useState(false)
  const [saving, setSaving] = useState(false)
  const [withdrawing, setWithdrawing] = useState(false)
  const [withdrawReason, setWithdrawReason] = useState('')

  // "Saved" is shown only once the save has really worked: onSave answers true or false (a failure is explained in a toast).
  async function submitDecision(event) {
    event.preventDefault()
    setSaving(true)
    const worked = await onSave({ status, note: explanation.trim() })
    setSaved(worked !== false)
    setSaving(false)
  }

  async function withdraw(event) {
    event.preventDefault()
    setSaving(true)
    const worked = await onRevoke(withdrawReason.trim())
    setSaving(false)
    if (worked !== false) { setWithdrawing(false); setWithdrawReason(''); setSaved(false) }
  }

  return (
    <section className="rounded-xl border border-slate-200 bg-white p-5 shadow-card">
      <div className="flex items-start gap-3">
        <span className="grid size-9 shrink-0 place-items-center rounded-lg bg-slate-100 text-slate-600"><ShieldCheck size={18} /></span>
        <div><h2 className="text-sm font-semibold text-slate-900">Manager review decision</h2><p className="mt-1 text-xs leading-5 text-slate-500">Record the human decision that controls the next workflow step.</p></div>
      </div>

      <form onSubmit={submitDecision} className="mt-5">
        <fieldset>
          <legend className="text-[10px] font-bold uppercase tracking-[0.12em] text-slate-400">Decision outcome</legend>
          <div className="mt-2 grid gap-2">
            {decisionOptions.map((option) => {
              const config = SITE_STATUS[option]
              const active = status === option
              return (
                <label key={option} className={cn('flex cursor-pointer items-center gap-3 rounded-lg border px-3 py-2.5 transition', active ? 'border-slate-400 bg-slate-50' : 'border-slate-200 hover:border-slate-300')}>
                  <input type="radio" name="decision" value={option} checked={active} onChange={() => { setStatus(option); setSaved(false) }} className="accent-slate-700" />
                  <span className="text-xs font-semibold text-slate-700">{config.label}</span>
                </label>
              )
            })}
          </div>
        </fieldset>

        <label className="mt-4 block">
          <span className="text-[10px] font-bold uppercase tracking-[0.12em] text-slate-400">Review explanation</span>
          <textarea
            value={explanation}
            onChange={(event) => { setExplanation(event.target.value); setSaved(false) }}
            required
            rows={4}
            placeholder="Explain the evidence, limitations, and recommended next step."
            className="mt-2 w-full resize-none rounded-lg border border-slate-200 bg-slate-50 px-3 py-2.5 text-xs leading-5 text-slate-700 outline-none transition placeholder:text-slate-400 focus:border-brand-400 focus:bg-white"
          />
        </label>

        {saved && <p role="status" className="mt-3 flex items-center gap-2 text-xs font-medium text-brand-700"><Check size={14} className="text-slate-600" />Decision saved across the workspace.</p>}

        <div className="mt-4 flex flex-col gap-2 sm:flex-row">
          <Button type="submit" disabled={saving} className="flex-1">{saving ? 'Saving…' : <>Save decision <Check size={15} /></>}</Button>
          <Button type="button" variant="secondary" onClick={onCreateTask} className="flex-1"><ClipboardPlus size={15} className="text-slate-600" />Create review task</Button>
        </div>
        {onScheduleVisit && <Button type="button" onClick={onScheduleVisit} variant="ghost" className="mt-2 w-full"><CalendarPlus size={15} className="text-slate-600" />Schedule field verification visit</Button>}
      </form>

      {existingDecision && (
        <div className="mt-4 border-t border-slate-100 pt-4 text-[10px] leading-4 text-slate-500">
          Last saved by {existingDecision.decidedBy} on {existingDecision.displayDate}.
          {onRevoke && !withdrawing && (
            <button type="button" onClick={() => setWithdrawing(true)} className="ml-2 inline-flex items-center gap-1 font-semibold text-slate-700 underline-offset-2 hover:underline"><Undo2 size={11} />Withdraw this decision</button>
          )}
          {onRevoke && withdrawing && (
            <form onSubmit={withdraw} className="mt-2 flex flex-col gap-2 sm:flex-row">
              <input value={withdrawReason} onChange={(event) => setWithdrawReason(event.target.value)} required minLength={3} maxLength={300} aria-label="Why withdraw the decision" placeholder="Why? (for example: clicked the wrong lake)" className="h-9 min-w-0 flex-1 rounded-lg border border-slate-200 px-3 text-xs text-slate-700 outline-none focus:border-brand-400" />
              <Button type="submit" disabled={saving} variant="secondary">Withdraw</Button>
              <Button type="button" variant="ghost" onClick={() => setWithdrawing(false)}>Keep it</Button>
            </form>
          )}
        </div>
      )}
    </section>
  )
}
