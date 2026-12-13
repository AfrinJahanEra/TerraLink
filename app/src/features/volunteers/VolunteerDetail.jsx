import { LoaderCircle, X } from 'lucide-react'
import { useEffect, useState } from 'react'
import { VOLUNTEER_STATUS } from '@/domain/volunteer'
import { Badge } from '@/shared/components/Badge'
import { Button } from '@/shared/components/Button'
import { api } from '@/shared/services/api'
import { formatDateTime } from '@/shared/utils/dates'
import { useAction, useLoad } from '@/features/volunteer/useLoad'

function Row({ label, children }) {
  return <div className="grid grid-cols-[7.5rem_minmax(0,1fr)] gap-2 py-1.5 text-sm"><dt className="text-xs text-slate-500">{label}</dt><dd className="min-w-0 break-words text-slate-800">{children || <span className="text-slate-400">Not given</span>}</dd></div>
}

function Lakes({ sites }) {
  if (!sites.length) return <span className="text-slate-400">None chosen</span>
  return <ul className="space-y-0.5">{sites.map((site) => <li key={site.site_id}>{site.site_name}<span className="ml-1.5 text-xs text-slate-500">{site.kind}{site.note ? ` · ${site.note}` : ''}</span></li>)}</ul>
}

/**
 * One volunteer, for the admin: the form as it is now, every request as it was when sent, and the answer. Rejecting needs
 * a note the volunteer will read. `onChanged` runs after an answer so the lists refresh.
 */
export function VolunteerDetail({ id, onClose, onChanged }) {
  const detail = useLoad(() => api.get(`/admin/volunteers/${id}`), id)
  const act = useAction()
  const [rejecting, setRejecting] = useState(false)
  const [note, setNote] = useState('')
  const data = detail.data

  useEffect(() => {
    const onKey = (event) => { if (event.key === 'Escape') onClose() }
    window.addEventListener('keydown', onKey)
    return () => window.removeEventListener('keydown', onKey)
  }, [onClose])

  async function review(decision, text = '') {
    const result = await act.run(() => api.post(`/admin/volunteers/${id}/review`, { decision, note: text.trim() || null }))
    if (result && result !== true) {
      detail.setData(result)
      setRejecting(false)
      setNote('')
      onChanged()
    }
  }

  const status = data ? VOLUNTEER_STATUS[data.status] : null
  return (
    <div className="fixed inset-0 z-[1000] grid place-items-center bg-slate-950/45 p-4 backdrop-blur-[2px]" role="dialog" aria-modal="true" aria-label="Volunteer">
      <button type="button" className="absolute inset-0 cursor-default" onClick={onClose} aria-label="Close" tabIndex={-1} />
      <section className="relative z-10 max-h-[calc(100vh-2rem)] w-full max-w-lg overflow-y-auto rounded-xl bg-white shadow-pop">
        <header className="flex items-start justify-between gap-3 px-5 pt-4">
          <div className="min-w-0"><h2 className="truncate text-base font-semibold text-slate-900">{data?.name ?? 'Volunteer'}</h2>{status && <div className="mt-1 flex items-center gap-2"><Badge tone={status.tone}>{status.label}</Badge><span className="text-xs text-slate-500">{status.admin}</span></div>}</div>
          <button type="button" onClick={onClose} aria-label="Close" className="grid size-8 shrink-0 place-items-center rounded-lg text-slate-500 hover:bg-slate-100"><X size={17} /></button>
        </header>

        {detail.loading && !data ? <div className="m-5 h-40 animate-pulse rounded-lg bg-slate-100" /> : !data ? <p role="alert" className="p-5 text-sm text-rose-700">{detail.error}</p> : (
          <div className="space-y-4 p-5 pt-3">
            <dl className="divide-y divide-slate-100">
              <Row label="Email">{data.email}</Row>
              <Row label="Phone">{data.phone}</Row>
              <Row label="Lives in">{[data.area, data.district].filter(Boolean).join(', ')}</Row>
              <Row label="Volunteered before">{data.has_experience === null ? '' : data.has_experience ? data.experience || 'Yes' : 'No, this is new for them'}</Row>
              <Row label="Lakes"><Lakes sites={data.sites} /></Row>
              {data.status === 'approved' && <Row label="Contributions">{String(data.tasks_contributed)}</Row>}
            </dl>

            {data.requests.length > 0 && (
              <section aria-label="Requests">
                <h3 className="text-xs font-bold uppercase tracking-[0.12em] text-slate-500">Requests</h3>
                <ul className="mt-2 space-y-2">
                  {data.requests.map((request) => (
                    <li key={request.id} className="rounded-lg border border-slate-200 px-3 py-2 text-xs leading-5 text-slate-600">
                      <p className="font-semibold text-slate-800">Sent {formatDateTime(request.submitted_at)} · {request.decision}</p>
                      <p>As sent: {request.snapshot.phone}, {request.snapshot.area}, {request.snapshot.district}; {request.snapshot.sites.length} {request.snapshot.sites.length === 1 ? 'lake' : 'lakes'}.</p>
                      {request.note && <p className="mt-0.5 italic">Note: {request.note}</p>}
                    </li>
                  ))}
                </ul>
              </section>
            )}

            {rejecting && (
              <label className="block"><span className="text-xs font-semibold text-slate-700">Why? The volunteer will read this.</span><textarea value={note} onChange={(event) => setNote(event.target.value)} rows={3} maxLength={500} autoFocus className="mt-1.5 w-full resize-none rounded-lg border border-slate-200 px-3 py-2 text-base leading-5 outline-none focus:border-brand-400 focus:ring-2 focus:ring-brand-100 sm:text-sm" /></label>
            )}
            {act.error && <p role="alert" className="text-xs font-medium text-rose-600">{act.error.message}</p>}

            <div className="flex flex-wrap justify-end gap-2 border-t border-slate-100 pt-4">
              {data.status === 'pending' && !rejecting && <><Button type="button" variant="secondary" onClick={() => setRejecting(true)}>Reject</Button><Button type="button" disabled={act.busy} onClick={() => review('approve')}>{act.busy ? <LoaderCircle size={15} className="animate-spin" /> : null}Add to the system</Button></>}
              {data.status === 'pending' && rejecting && <><Button type="button" variant="secondary" onClick={() => setRejecting(false)}>Back</Button><Button type="button" disabled={act.busy || note.trim().length < 5} onClick={() => review('reject', note)}>Send rejection</Button></>}
              {data.status === 'approved' && <Button type="button" variant="secondary" disabled={act.busy} onClick={() => review('suspend')}>Pause access</Button>}
              {data.status === 'suspended' && <Button type="button" disabled={act.busy} onClick={() => review('reinstate')}>Restore access</Button>}
              {['draft', 'rejected'].includes(data.status) && <span className="mr-auto text-xs text-slate-500">Nothing to decide until they send a request.</span>}
            </div>
          </div>
        )}
      </section>
    </div>
  )
}
