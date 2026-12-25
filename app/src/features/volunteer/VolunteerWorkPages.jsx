import { Award, Download, LoaderCircle, ShieldCheck } from 'lucide-react'
import { useState } from 'react'
import { Link, useParams } from 'react-router-dom'
import { ASSIGNMENT_STATUS, nextMilestone, verifyUrl } from '@/domain/volunteer'
import { Badge } from '@/shared/components/Badge'
import { Button } from '@/shared/components/Button'
import { api } from '@/shared/services/api'
import { formatShortDate } from '@/shared/utils/dates'
import { downloadCertificate } from './certificatePdf'
import { describeWhen } from './assignmentWhen'
import { useAction, useLoad } from './useLoad'

const card = 'rounded-2xl border border-slate-200 bg-white p-4 shadow-card sm:p-5'

function Empty({ children }) {
  return <p className="rounded-2xl border border-dashed border-slate-300 bg-white px-5 py-12 text-center text-sm text-slate-500">{children}</p>
}

/** What the project manager has asked the volunteer to do: answer each offer, and see what is done. */
export function VolunteerAssignmentsPage() {
  const list = useLoad(() => api.get('/me/volunteer/assignments'))
  const form = useLoad(() => api.get('/me/volunteer'))
  const answer = useAction()
  const [busyId, setBusyId] = useState(null)

  async function respond(id, accept) {
    setBusyId(id)
    await answer.run(() => api.post(`/me/volunteer/assignments/${id}/respond`, { accept }))
    setBusyId(null)
    await list.reload()
  }

  const items = list.data ?? []
  const approved = form.data?.status === 'approved'
  return (
    <div className="animate-fade-in space-y-4 pb-8">
      <header>
        <h1 className="text-xl font-bold tracking-tight text-slate-950 sm:text-2xl">My assignments</h1>
        <p className="mt-1 text-sm text-slate-500">The project manager assigns you to lakes you marked. Accept the ones you can do.</p>
      </header>
      {list.loading && !list.data ? <div className="h-40 animate-pulse rounded-2xl bg-slate-200/60" /> : list.error ? <p role="alert" className="text-sm text-rose-700">{list.error}</p> : items.length === 0 ? (
        <Empty>{approved ? 'Nothing yet. When the project manager asks you to help at a lake, it appears here.' : <>You can be assigned once the admin has added you. <Link to="/volunteer" className="font-semibold text-brand-700 hover:underline">Finish your details</Link> and send your request.</>}</Empty>
      ) : (
        <ul className="space-y-3">
          {items.map((item) => {
            const status = ASSIGNMENT_STATUS[item.status]
            return (
              <li key={item.id} className={card}>
                <div className="flex flex-wrap items-start justify-between gap-2">
                  <div className="min-w-0"><p className="text-sm font-semibold text-slate-900">{item.site_name}</p>{item.task_title && <p className="text-xs text-slate-600">Task: {item.task_title}</p>}</div>
                  <Badge tone={status.tone}>{status.label}</Badge>
                </div>
                <p className="mt-1 text-[11px] text-slate-500">Asked by {item.assigned_by} on {formatShortDate(item.created_at)}</p>
                {describeWhen(item.starts_at, item.meeting_place) && <p className="mt-2 text-xs font-semibold text-slate-800">{describeWhen(item.starts_at, item.meeting_place)}</p>}
                {item.note && <p className="mt-2 rounded-lg bg-slate-50 px-3 py-2 text-xs leading-5 text-slate-700">{item.note}</p>}
                {item.status === 'completed' && <p className="mt-2 text-xs font-medium text-slate-600">{item.contributed ? 'Thank you: this counts towards your certificates.' : 'Marked as not contributed, so it does not count towards certificates.'}</p>}
                {item.status === 'offered' && (
                  <div className="mt-3 flex gap-2">
                    <Button type="button" disabled={busyId === item.id} onClick={() => respond(item.id, true)}>{busyId === item.id ? <LoaderCircle size={15} className="animate-spin" /> : null}Accept</Button>
                    <Button type="button" variant="secondary" disabled={busyId === item.id} onClick={() => respond(item.id, false)}>Decline</Button>
                  </div>
                )}
              </li>
            )
          })}
        </ul>
      )}
      {answer.error && <p role="alert" className="text-xs font-medium text-rose-600">{answer.error.message}</p>}
    </div>
  )
}

/** Certificates the admin has issued, each downloadable and checkable. */
export function VolunteerCertificatesPage() {
  const list = useLoad(() => api.get('/me/volunteer/certificates'))
  const form = useLoad(() => api.get('/me/volunteer'))
  const [busyId, setBusyId] = useState(null)
  const [failed, setFailed] = useState('')
  const items = list.data ?? []
  const milestone = nextMilestone(form.data?.tasks_contributed ?? 0)

  async function download(item) {
    setBusyId(item.id)
    setFailed('')
    try { await downloadCertificate(item) } catch { setFailed('The certificate could not be made. Try again.') }
    setBusyId(null)
  }

  return (
    <div className="animate-fade-in space-y-4 pb-8">
      <header>
        <h1 className="text-xl font-bold tracking-tight text-slate-950 sm:text-2xl">My certificates</h1>
        <p className="mt-1 text-sm text-slate-500">You earn one for each task you contribute to, and another at 5, 10 and 25 contributions. The admin issues them.</p>
      </header>
      {form.data && <p className={`${card} text-sm text-slate-700`}><strong className="font-bold tabular-nums text-slate-950">{form.data.tasks_contributed}</strong> {form.data.tasks_contributed === 1 ? 'contribution' : 'contributions'} so far.{milestone ? ` ${milestone.remaining} more for the ${milestone.goal}-contribution certificate.` : ' You have reached every milestone.'}</p>}
      {list.loading && !list.data ? <div className="h-40 animate-pulse rounded-2xl bg-slate-200/60" /> : list.error ? <p role="alert" className="text-sm text-rose-700">{list.error}</p> : items.length === 0 ? (
        <Empty>No certificates yet. When the project manager confirms a task you contributed to, the admin issues your certificate here.</Empty>
      ) : (
        <ul className="grid gap-3 sm:grid-cols-2">
          {items.map((item) => (
            <li key={item.id} className={card}>
              <span className="grid size-10 place-items-center rounded-full bg-brand-50 text-brand-700"><Award size={20} /></span>
              <p className="mt-3 text-sm font-semibold text-slate-900">{item.title}</p>
              <p className="mt-0.5 text-[11px] text-slate-500">Issued {formatShortDate(item.issued_at)} · contribution {item.tasks_count}</p>
              <p className="mt-2 font-mono text-[11px] text-slate-600">{item.code}</p>
              <div className="mt-3 flex flex-wrap items-center gap-2">
                <Button type="button" variant="secondary" className="min-h-9" disabled={busyId === item.id} onClick={() => download(item)}>{busyId === item.id ? <LoaderCircle size={15} className="animate-spin" /> : <Download size={15} />}Download PDF</Button>
                <a href={verifyUrl(window.location.origin, item.code)} target="_blank" rel="noreferrer" className="text-xs font-semibold text-brand-700 hover:underline">Check this certificate</a>
              </div>
            </li>
          ))}
        </ul>
      )}
      {failed && <p role="alert" className="text-xs font-medium text-rose-600">{failed}</p>}
    </div>
  )
}

/** The public page behind a certificate's code: it says whether the certificate is real and who it is for. */
export function CertificateVerifyPage() {
  const { code } = useParams()
  const result = useLoad(() => api.get(`/public/certificates/${encodeURIComponent(code)}`), code)
  const found = result.data
  return (
    <main className="grid min-h-svh place-items-center bg-slate-100 px-4 py-10">
      <div className="w-full max-w-md rounded-2xl border border-slate-200 bg-white p-6 text-center shadow-card sm:p-8">
        <Link to="/" className="text-xs font-semibold uppercase tracking-[0.18em] text-brand-700">TerraLink</Link>
        {result.loading ? <LoaderCircle size={22} className="mx-auto mt-8 animate-spin text-slate-400" /> : found ? (
          <>
            <span className={`mx-auto mt-6 grid size-12 place-items-center rounded-full text-white ${found.status === 'revoked' ? 'bg-rose-600' : 'bg-brand-700'}`}><ShieldCheck size={24} /></span>
            <h1 className="mt-4 text-lg font-bold text-slate-950">{found.status === 'revoked' ? 'This certificate was withdrawn' : 'This certificate is real'}</h1>
            {found.status === 'revoked' && <p role="alert" className="mt-2 text-sm leading-6 text-rose-700">The code exists, but TerraLink withdrew the certificate{found.revoked_at ? ` on ${formatShortDate(found.revoked_at)}` : ''}. Do not rely on it.</p>}
            <p className="mt-4 text-2xl font-bold tracking-tight text-brand-800">{found.volunteer_name}</p>
            <p className="mt-1 text-sm text-slate-700">{found.title}</p>
            <p className="mt-3 text-xs text-slate-500">Contribution {found.tasks_count} · issued {formatShortDate(found.issued_at)}</p>
            <p className="mt-4 font-mono text-[11px] text-slate-500">{found.code}</p>
          </>
        ) : (
          <>
            <h1 className="mt-8 text-lg font-bold text-slate-950">No certificate has that code</h1>
            <p className="mt-2 text-sm leading-6 text-slate-600">Check the code for typing mistakes. {result.error && result.error !== 'No certificate has that code.' ? result.error : 'A certificate only counts once TerraLink has issued it.'}</p>
          </>
        )}
      </div>
    </main>
  )
}
