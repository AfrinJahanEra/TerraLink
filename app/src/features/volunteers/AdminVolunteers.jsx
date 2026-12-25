import { LoaderCircle } from 'lucide-react'
import { useState } from 'react'
import { VOLUNTEER_STATUS } from '@/domain/volunteer'
import { Badge } from '@/shared/components/Badge'
import { Button } from '@/shared/components/Button'
import { CapsuleTabs } from '@/shared/components/CapsuleTabs'
import { api } from '@/shared/services/api'
import { formatShortDate } from '@/shared/utils/dates'
import { useAction, useLoad } from '@/features/volunteer/useLoad'
import { VolunteerDetail } from './VolunteerDetail'

const card = 'rounded-2xl border border-slate-200 bg-white shadow-card'

function VolunteerRow({ item, onOpen }) {
  const status = VOLUNTEER_STATUS[item.status]
  return (
    <li>
      <button type="button" onClick={() => onOpen(item.id)} className="flex w-full flex-wrap items-center justify-between gap-2 px-4 py-3 text-left transition hover:bg-slate-50">
        <span className="min-w-0"><span className="block truncate text-sm font-semibold text-slate-900">{item.name}</span><span className="block truncate text-xs text-slate-500">{[item.area, item.district].filter(Boolean).join(', ') || 'Details not filled in'} · {item.site_count} {item.site_count === 1 ? 'lake' : 'lakes'}{item.status === 'approved' ? ` · ${item.tasks_contributed} contributed` : ''}</span></span>
        <span className="flex shrink-0 items-center gap-2"><Badge tone={status.tone}>{status.label}</Badge>{item.requested_at && <span className="hidden text-[11px] text-slate-400 sm:inline">{formatShortDate(item.requested_at)}</span>}</span>
      </button>
    </li>
  )
}

function Certificates() {
  const [filter, setFilter] = useState('pending')
  const list = useLoad(() => api.get(`/admin/certificates?status=${filter}`), filter)
  const issue = useAction()
  const [busyId, setBusyId] = useState(null)
  const [revoking, setRevoking] = useState(null) // the certificate being withdrawn, with the reason being typed
  const revoke = useAction()

  async function withdraw(event) {
    event.preventDefault()
    setBusyId(revoking.id)
    const worked = await revoke.run(() => api.post(`/admin/certificates/${revoking.id}/revoke`, { reason: revoking.reason.trim() }))
    setBusyId(null)
    if (worked) { setRevoking(null); await list.reload() }
  }

  async function give(id) {
    setBusyId(id)
    await issue.run(() => api.post(`/admin/certificates/${id}/issue`))
    setBusyId(null)
    await list.reload()
  }

  const items = list.data ?? []
  return (
    <div className="space-y-3">
      <div className="flex items-center justify-between gap-2">
        <p className="text-xs text-slate-500">A certificate is made when the project manager confirms a volunteer contributed. It reaches the volunteer when you issue it.</p>
        <CapsuleTabs tabs={[{ id: 'pending', label: 'To issue' }, { id: 'issued', label: 'Issued' }, { id: 'revoked', label: 'Withdrawn' }]} value={filter} onChange={setFilter} label="Certificates" idPrefix="certs" size="sm" />
      </div>
      <div className={card}>
        {list.loading && !list.data ? <div className="m-4 h-24 animate-pulse rounded-lg bg-slate-100" /> : items.length === 0 ? <p className="px-5 py-10 text-center text-sm text-slate-500">{filter === 'pending' ? 'No certificates are waiting.' : 'None issued yet.'}</p> : (
          <ul className="divide-y divide-slate-100">
            {items.map((item) => (
              <li key={item.id} className="flex flex-wrap items-center justify-between gap-2 px-4 py-3">
                <span className="min-w-0"><span className="block truncate text-sm font-semibold text-slate-900">{item.volunteer_name}</span><span className="block truncate text-xs text-slate-500">{item.title} · contribution {item.tasks_count}{item.code ? ` · ${item.code}` : ''}</span></span>
                {item.status === 'revoked' ? <Badge tone="neutral">Withdrawn {formatShortDate(item.revoked_at)}</Badge> : item.status === 'pending' ? <Button type="button" className="min-h-9" disabled={busyId === item.id} onClick={() => give(item.id)}>{busyId === item.id ? <LoaderCircle size={15} className="animate-spin" /> : null}Issue</Button> : <span className="flex items-center gap-2"><Badge tone="brandDeep">Issued {formatShortDate(item.issued_at)}</Badge><button type="button" onClick={() => setRevoking({ id: item.id, reason: '' })} className="text-xs font-semibold text-rose-700 hover:underline">Withdraw</button></span>}
                {revoking?.id === item.id && (
                  <form onSubmit={withdraw} className="flex w-full flex-col gap-2 sm:flex-row">
                    <input value={revoking.reason} onChange={(event) => setRevoking({ ...revoking, reason: event.target.value })} required minLength={3} maxLength={300} aria-label="Why withdraw this certificate" placeholder="Why? (it is shown to whoever checks the code)" className="h-9 min-w-0 flex-1 rounded-lg border border-slate-200 px-3 text-xs outline-none focus:border-brand-400" />
                    <Button type="submit" disabled={busyId === item.id} className="min-h-9 bg-rose-600 hover:bg-rose-700">Withdraw</Button>
                    <Button type="button" variant="ghost" className="min-h-9" onClick={() => setRevoking(null)}>Keep it</Button>
                  </form>
                )}
              </li>
            ))}
          </ul>
        )}
      </div>
      {(issue.error || revoke.error) && <p role="alert" className="text-xs font-medium text-rose-600">{(issue.error ?? revoke.error).message}</p>}
    </div>
  )
}

/** The admin's side: who asked to volunteer (and the answer), everyone who signed up, and the certificates to issue. */
export function AdminVolunteers() {
  const [tab, setTab] = useState('requests')
  const [open, setOpen] = useState(null)
  const [status, setStatus] = useState('')
  const all = useLoad(() => api.get('/admin/volunteers'))
  const pending = (all.data ?? []).filter((item) => item.status === 'pending')
  const shown = (all.data ?? []).filter((item) => (status ? item.status === status : true))

  return (
    <div className="space-y-4">
      <CapsuleTabs tabs={[{ id: 'requests', label: `Requests${pending.length ? ` (${pending.length})` : ''}` }, { id: 'everyone', label: 'Everyone' }, { id: 'certificates', label: 'Certificates' }]} value={tab} onChange={setTab} label="Volunteers" idPrefix="vol" />
      {all.error && <p role="alert" className="text-sm text-rose-700">{all.error}</p>}

      {tab === 'requests' && (
        <div className={card}>
          {all.loading && !all.data ? <div className="m-4 h-24 animate-pulse rounded-lg bg-slate-100" /> : pending.length === 0 ? <p className="px-5 py-12 text-center text-sm text-slate-500">No requests are waiting.</p> : (
            <ul className="divide-y divide-slate-100">{pending.map((item) => <VolunteerRow key={item.id} item={item} onOpen={setOpen} />)}</ul>
          )}
        </div>
      )}

      {tab === 'everyone' && (
        <div className="space-y-3">
          <label className="block w-48"><span className="sr-only">Show</span>
            <select value={status} onChange={(event) => setStatus(event.target.value)} className="h-9 w-full rounded-lg border border-slate-200 bg-white px-3 text-base text-slate-700 outline-none focus:border-brand-400 sm:text-xs">
              <option value="">Everyone</option>
              {Object.entries(VOLUNTEER_STATUS).map(([id, item]) => <option key={id} value={id}>{item.label}</option>)}
            </select>
          </label>
          <div className={card}>
            {shown.length === 0 ? <p className="px-5 py-10 text-center text-sm text-slate-500">Nobody here yet.</p> : <ul className="divide-y divide-slate-100">{shown.map((item) => <VolunteerRow key={item.id} item={item} onOpen={setOpen} />)}</ul>}
          </div>
        </div>
      )}

      {tab === 'certificates' && <Certificates />}
      {open && <VolunteerDetail id={open} onClose={() => setOpen(null)} onChanged={all.reload} />}
    </div>
  )
}
