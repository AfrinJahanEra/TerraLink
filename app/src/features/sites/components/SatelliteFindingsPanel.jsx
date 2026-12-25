import { ClipboardPlus, Satellite } from 'lucide-react'
import { useEffect, useState } from 'react'
import { api } from '@/shared/services/api'
import { Button } from '@/shared/components/Button'
import { cn } from '@/shared/utils/cn'

const CLASS_LABEL = { debris: 'Floating debris', floating_vegetation: 'Floating plants', oil: 'Oil-like film' }
const STATUS = { new: ['To check', 'bg-amber-50 text-amber-800'], confirmed: ['Confirmed', 'bg-emerald-50 text-emerald-800'], dismissed: ['Dismissed', 'bg-slate-100 text-slate-600'] }

/**
 * What the server's satellite waste model flagged at this lake. These are leads to check, not proof: the model learned on
 * sea scenes, a 10 m pixel cannot see litter, and floating plants are not always waste. A manager confirms a finding (then it
 * can become a task) or dismisses it with a reason. Only shown when the app talks to the server, which makes the findings.
 */
export function SatelliteFindingsPanel({ site, canReview, onCreateTask, onChanged }) {
  const [state, setState] = useState({ loading: true, findings: [], error: '' })
  const [dismissing, setDismissing] = useState(null)
  const [reason, setReason] = useState('')
  const [busy, setBusy] = useState(false)
  const [problem, setProblem] = useState('')

  const [reloads, setReloads] = useState(0)

  useEffect(() => {
    let current = true
    api.get(`/sites/${encodeURIComponent(site.id)}/satellite-waste`)
      .then((answer) => { if (current) setState({ loading: false, findings: answer.findings ?? [], error: '' }) })
      .catch((error) => { if (current) setState({ loading: false, findings: [], error: error instanceof Error ? error.message : 'The findings could not be loaded.' }) })
    return () => { current = false }
  }, [site.id, reloads])

  async function review(finding, status, note) {
    setBusy(true)
    setProblem('')
    try {
      await api.post(`/satellite-waste/${finding.id}/review`, { status, note: note || null })
      setDismissing(null)
      setReason('')
      setReloads((count) => count + 1)
      onChanged?.()
    } catch (error) {
      setProblem(error instanceof Error ? error.message : 'That could not be saved.')
    } finally {
      setBusy(false)
    }
  }

  if (state.loading) return null
  if (!state.findings.length && !state.error) return null

  return (
    <section className="rounded-xl border border-slate-200 bg-white p-5 shadow-card" aria-labelledby={`findings-${site.id}`}>
      <div className="flex items-start gap-3">
        <span className="grid size-9 shrink-0 place-items-center rounded-lg bg-slate-100 text-slate-600"><Satellite size={17} /></span>
        <div>
          <h2 id={`findings-${site.id}`} className="text-sm font-semibold text-slate-900">Satellite waste findings</h2>
          <p className="mt-1 text-xs leading-5 text-slate-500">Leads to check on the ground, not proof. A 10 m pixel cannot see litter, and floating plants are not always waste.</p>
        </div>
      </div>

      {state.error && <p role="alert" className="mt-3 text-xs font-medium text-rose-600">{state.error}</p>}
      {problem && <p role="alert" className="mt-3 text-xs font-medium text-rose-600">{problem}</p>}

      <ul className="mt-4 divide-y divide-slate-100 border-y border-slate-100">
        {state.findings.map((finding) => {
          const [label, tone] = STATUS[finding.status] ?? STATUS.new
          return (
            <li key={finding.id} className="py-3 text-xs">
              <div className="flex flex-wrap items-center gap-2">
                <span className="font-semibold text-slate-800">{CLASS_LABEL[finding.waste_class] ?? finding.waste_class}</span>
                <span className="text-slate-500">{Math.round(finding.area_m2).toLocaleString('en-US')} m² · {Math.round(finding.mean_prob * 100)}% sure</span>
                <span className={cn('ml-auto rounded-full px-2 py-0.5 text-[10px] font-bold uppercase tracking-wider', tone)}>{label}</span>
              </div>
              {finding.review_note && <p className="mt-1 text-slate-500">{finding.reviewed_by ? `${finding.reviewed_by}: ` : ''}{finding.review_note}</p>}
              {finding.task_id && <p className="mt-1 text-slate-500">Task {finding.task_id} was made from this finding.</p>}

              {canReview && finding.status === 'new' && dismissing !== finding.id && (
                <div className="mt-2 flex flex-wrap gap-2">
                  <Button type="button" variant="secondary" disabled={busy} onClick={() => review(finding, 'confirmed')} className="h-8 px-3 text-xs">Confirm</Button>
                  <Button type="button" variant="ghost" disabled={busy} onClick={() => setDismissing(finding.id)} className="h-8 px-3 text-xs">Dismiss…</Button>
                </div>
              )}
              {canReview && finding.status === 'confirmed' && !finding.task_id && onCreateTask && (
                <Button type="button" variant="secondary" onClick={() => onCreateTask(finding)} className="mt-2 h-8 px-3 text-xs"><ClipboardPlus size={13} />Create a task</Button>
              )}
              {dismissing === finding.id && (
                <form onSubmit={(event) => { event.preventDefault(); review(finding, 'dismissed', reason.trim()) }} className="mt-2 flex flex-col gap-2 sm:flex-row">
                  <input value={reason} onChange={(event) => setReason(event.target.value)} required maxLength={300} aria-label="Why dismiss this finding" placeholder="Why? (for example: it is water hyacinth, not waste)" className="h-8 min-w-0 flex-1 rounded-lg border border-slate-200 px-3 text-xs text-slate-700 outline-none focus:border-brand-400" />
                  <Button type="submit" disabled={busy || !reason.trim()} className="h-8 px-3 text-xs">Dismiss</Button>
                  <Button type="button" variant="ghost" onClick={() => setDismissing(null)} className="h-8 px-3 text-xs">Cancel</Button>
                </form>
              )}
            </li>
          )
        })}
      </ul>
    </section>
  )
}
