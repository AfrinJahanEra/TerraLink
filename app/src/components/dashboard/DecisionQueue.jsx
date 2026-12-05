import { ArrowRight, Undo2 } from 'lucide-react'
import { useRef, useState } from 'react'
import { Link, useNavigate } from 'react-router-dom'
import { cn } from '../../utils/cn'
import { Button } from '../ui/Button'
import { ReportDetail } from '../community/ReportDetail'
import { DecisionPanel } from '../site/DecisionPanel'

/**
 * The decision queue as a split view: the list on the left, the selected item on the right.
 * Reports can be verified or rejected right here; every other item opens its own page with one
 * clear primary action. A resolved report leaves the queue and an Undo line stays on screen.
 */
export function DecisionQueue({ view, items, reports, siteName, canReview, onReview, tasks = [], onReviewCompletion = null, sites = [], decisions = {}, onDecideSite = null }) {
  const navigate = useNavigate()
  const [selectedId, setSelectedId] = useState(null)
  const [last, setLast] = useState(null)
  const [reason, setReason] = useState('')
  const [rejecting, setRejecting] = useState(false)
  const [error, setError] = useState('')
  const paneRef = useRef(null)

  const selected = items.find((item) => item.id === selectedId) ?? items[0]
  const report = selected?.reportId ? reports.find((entry) => entry.id === selected.reportId) : null
  const task = selected?.taskId ? tasks.find((entry) => entry.id === selected.taskId) : null
  const submission = task?.submissions?.at(-1)
  const site = selected?.siteId ? sites.find((entry) => entry.id === selected.siteId) : null

  // On a phone the pane sits below the list, so bring it into view after a tap.
  function focusPane() {
    if (window.matchMedia('(min-width: 1024px)').matches) return
    requestAnimationFrame(() => paneRef.current?.scrollIntoView({ behavior: 'smooth', block: 'start' }))
  }

  function resolve(status, note, label) {
    onReview(report.id, status, note)
    setLast({ id: report.id, label, undoable: true })
    setSelectedId(null)
    setRejecting(false)
    setReason('')
    setError('')
  }

  function reject() {
    if (reason.trim().length < 5) {
      setError('Give a short reason so the reporter and the audit trail show why.')
      return
    }
    resolve('rejected', reason.trim(), `Rejected ${report.id}`)
  }

  function reviewTask(decision) {
    if (decision === 'returned' && reason.trim().length < 5) {
      setError('Say what still needs doing so the team can act on it.')
      return
    }
    try {
      onReviewCompletion(task.id, { decision, outcome: 'resolved', note: reason.trim() || 'Work accepted', aiCheck: null })
    } catch (failure) {
      setError(failure instanceof Error ? failure.message : 'The review could not be saved.')
      return
    }
    setLast({ id: task.id, label: decision === 'approved' ? `Approved ${task.id}` : `Returned ${task.id} for more work`, undoable: false })
    setSelectedId(null)
    setRejecting(false)
    setReason('')
    setError('')
  }

  function decideSite({ status, note }) {
    const now = new Date()
    onDecideSite({
      siteId: site.id,
      status,
      note,
      decidedAt: now.toISOString(),
      displayDate: new Intl.DateTimeFormat('en-GB', { day: '2-digit', month: 'short', year: 'numeric' }).format(now),
    })
    setLast({ id: site.id, label: `Decision saved for ${site.name}`, undoable: false })
    setSelectedId(null)
  }

  function undo() {
    onReview(last.id, 'pending', 'Returned to the queue by the reviewer')
    setSelectedId(last.id)
    setLast(null)
  }

  return (
    <section aria-label={view.priorityTitle}>
      {last && (
        <p role="status" className="mb-3 flex items-center justify-between gap-3 border border-brand-200 bg-brand-50 px-4 py-2.5 text-[14px] text-slate-800">
          <span>{last.label}.</span>
          {last.undoable
            ? <button type="button" onClick={undo} className="inline-flex items-center gap-1.5 font-semibold text-brand-700 hover:text-brand-900"><Undo2 size={14} />Undo</button>
            : <button type="button" onClick={() => setLast(null)} className="font-semibold text-slate-600 hover:text-slate-900">Dismiss</button>}
        </p>
      )}

      {items.length ? (
        <div className="grid gap-6 lg:grid-cols-[minmax(0,5fr)_minmax(0,6fr)]">
          <ol className="border-t border-slate-900">
            {items.map((item, index) => {
              const Icon = item.icon
              const active = item.id === selected.id
              return (
                <li key={item.id} className="border-b border-slate-200">
                  <button
                    type="button"
                    onClick={() => { setSelectedId(item.id); setRejecting(false); setReason(''); setError(''); focusPane() }}
                    aria-current={active ? 'true' : undefined}
                    className={cn('flex w-full items-center gap-4 px-2 py-3.5 text-left transition', active ? 'bg-brand-100' : 'hover:bg-slate-100')}
                  >
                    <span className="w-5 font-mono text-[12.5px] text-slate-500">{index + 1}</span>
                    <Icon size={16} className="shrink-0 text-slate-600" aria-hidden="true" />
                    <span className="min-w-0 flex-1">
                      <span className="block text-[15px] font-semibold text-slate-900">{item.title}</span>
                      <span className="mt-0.5 block text-[13px] text-slate-600">{item.detail}</span>
                    </span>
                  </button>
                </li>
              )
            })}
          </ol>

          <div ref={paneRef} className="scroll-mt-20 border-t border-slate-900 pt-4 lg:min-h-[320px]">
            {report ? (
              <ReportDetail report={report} siteName={siteName(report.siteId)} showPrivate>
                {canReview ? (
                  <div className="mt-5 border-t border-slate-200 pt-4">
                    {rejecting ? (
                      <>
                        <label className="block text-[13px] font-semibold text-slate-800">Reason for rejecting
                          <textarea value={reason} onChange={(event) => { setReason(event.target.value); setError('') }} rows={2} className="mt-1.5 w-full border border-slate-300 bg-white px-3 py-2 text-[14px] outline-none focus:border-brand-600" />
                        </label>
                        {error && <p role="alert" className="mt-1.5 text-[13px] font-medium text-rose-700">{error}</p>}
                        <div className="mt-3 flex gap-2">
                          <Button type="button" variant="secondary" onClick={reject}>Reject report</Button>
                          <Button type="button" variant="ghost" onClick={() => setRejecting(false)}>Cancel</Button>
                        </div>
                      </>
                    ) : (
                      <div className="flex flex-wrap gap-2">
                        <Button type="button" onClick={() => resolve('verified', 'Evidence accepted', `Verified ${report.id}`)}>Verify report</Button>
                        <Button type="button" variant="secondary" onClick={() => setRejecting(true)}>Reject</Button>
                        <Button as={Link} to={selected.to} variant="ghost">Open in reports</Button>
                      </div>
                    )}
                  </div>
                ) : null}
              </ReportDetail>
            ) : site && onDecideSite ? (
              <div>
                <h3 className="font-serif text-[24px] font-medium leading-tight text-slate-900">{site.name}</h3>
                <p className="mt-1 text-[13px] text-slate-600">{site.location} · {site.area} mapped area</p>
                {site.reviewNote && <p className="mt-3 text-[14px] leading-6 text-slate-700">{site.reviewNote}</p>}
                <div className="mt-4">
                  <DecisionPanel
                    key={site.id}
                    site={site}
                    existingDecision={decisions[site.id]}
                    onSave={decideSite}
                    onCreateTask={() => navigate(`/tasks?new=task&site=${site.id}`)}
                    onScheduleVisit={null}
                  />
                </div>
                <Link to={selected.to} className="mt-3 inline-flex items-center gap-1 text-[13px] font-semibold text-brand-700 hover:text-brand-900">Open the satellite evidence <ArrowRight size={14} /></Link>
              </div>
            ) : task && submission && onReviewCompletion ? (
              <div>
                <h3 className="font-serif text-[24px] font-medium leading-tight text-slate-900">{task.title}</h3>
                <p className="mt-1 text-[13px] text-slate-600">{selected.detail}</p>
                <p className="mt-4 text-[12px] font-semibold text-slate-500">What was done</p>
                <p className="mt-1 text-[14px] leading-6 text-slate-800">{submission.summary}</p>
                {submission.followUp && <p className="mt-2 text-[13px] text-slate-600"><strong className="font-semibold">Still to do:</strong> {submission.followUp}</p>}
                <label className="mt-4 block text-[13px] font-semibold text-slate-800">Note <span className="font-normal text-slate-500">(required to return)</span>
                  <textarea value={reason} onChange={(event) => { setReason(event.target.value); setError('') }} rows={2} className="mt-1.5 w-full border border-slate-300 bg-white px-3 py-2 text-[14px] outline-none focus:border-brand-600" />
                </label>
                {error && <p role="alert" className="mt-1.5 text-[13px] font-medium text-rose-700">{error}</p>}
                <div className="mt-3 flex flex-wrap gap-2">
                  <Button type="button" onClick={() => reviewTask('approved')}>Approve and complete</Button>
                  <Button type="button" variant="secondary" onClick={() => reviewTask('returned')}>Return for more work</Button>
                  <Button as={Link} to={selected.to} variant="ghost">Open task</Button>
                </div>
              </div>
            ) : (
              <div>
                <h3 className="font-serif text-[24px] font-medium leading-tight text-slate-900">{selected.title}</h3>
                <p className="mt-2 text-[14px] leading-6 text-slate-600">{selected.detail}</p>
                <Button as={Link} to={selected.to} className="mt-5">Open<ArrowRight size={15} /></Button>
              </div>
            )}
          </div>
        </div>
      ) : (
        <p className="border-y border-slate-200 py-8 text-[14px] text-slate-600">Everything has been looked at. New reports and task changes will appear here.</p>
      )}

      <Link to={view.priorityLink} className="inline-flex items-center gap-1 py-3 text-[13px] font-semibold text-brand-700 hover:text-brand-900">{view.priorityLinkLabel} <ArrowRight size={14} /></Link>
    </section>
  )
}
