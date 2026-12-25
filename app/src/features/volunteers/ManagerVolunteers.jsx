import { LoaderCircle } from 'lucide-react'
import { useMemo, useState } from 'react'
import { ASSIGNMENT_STATUS, assignmentActions } from '@/domain/volunteer'
import { isTaskClosed } from '@/domain/status'
import { Badge } from '@/shared/components/Badge'
import { Button } from '@/shared/components/Button'
import { api } from '@/shared/services/api'
import { formatShortDate } from '@/shared/utils/dates'
import { describeWhen } from '@/features/volunteer/assignmentWhen'
import { useAction, useLoad } from '@/features/volunteer/useLoad'
import { useApp } from '@/store/useApp'

const card = 'rounded-2xl border border-slate-200 bg-white shadow-card'
const field = 'h-9 w-full rounded-lg border border-slate-200 bg-white px-3 text-base text-slate-700 outline-none focus:border-brand-400 sm:text-xs'

function Candidate({ person, siteId, tasks, onAssigned }) {
  const [open, setOpen] = useState(false)
  const [taskId, setTaskId] = useState('')
  const [note, setNote] = useState('')
  const [when, setWhen] = useState('')
  const [place, setPlace] = useState('')
  const assign = useAction()

  async function send() {
    const result = await assign.run(() => api.post('/volunteer-assignments', { volunteer_id: person.id, site_id: siteId, task_id: taskId || null, note: note.trim() || null, starts_at: when || null, meeting_place: place.trim() || null }))
    if (result) { setOpen(false); setTaskId(''); setNote(''); setWhen(''); setPlace(''); onAssigned() }
  }

  return (
    <li className="px-4 py-3">
      <div className="flex flex-wrap items-start justify-between gap-2">
        <div className="min-w-0">
          <p className="text-sm font-semibold text-slate-900">{person.name} <Badge tone={person.kind === 'available' ? 'brand' : 'neutral'} className="ml-1 px-2 py-0.5 text-[10px]">{person.kind === 'available' ? 'Available' : 'Interested'}</Badge></p>
          <p className="mt-0.5 text-xs text-slate-500">{[person.area, person.district].filter(Boolean).join(', ')} · {person.phone || 'no phone'} · {person.tasks_contributed} contributed{person.open_assignments ? ` · ${person.open_assignments} open` : ''}</p>
          <p className="mt-0.5 text-xs text-slate-500">{person.has_experience ? person.experience : 'New to volunteering'}{person.note ? ` · Note: ${person.note}` : ''}</p>
        </div>
        {!open && <Button type="button" className="min-h-9" onClick={() => setOpen(true)}>Assign</Button>}
      </div>
      {open && (
        <div className="mt-3 space-y-2 rounded-xl bg-slate-50 p-3">
          <label className="block"><span className="text-[11px] font-semibold text-slate-700">Task at this lake (optional)</span>
            <select value={taskId} onChange={(event) => setTaskId(event.target.value)} className={field}><option value="">No particular task</option>{tasks.map((task) => <option key={task.id} value={task.id}>{task.id} · {task.title}</option>)}</select>
          </label>
          <label className="block"><span className="text-[11px] font-semibold text-slate-700">Note for the volunteer (optional)</span><input value={note} onChange={(event) => setNote(event.target.value)} maxLength={500} placeholder="When, what to bring" className={field} /></label>
          <div className="grid gap-2 sm:grid-cols-2">
            <label className="block"><span className="text-[11px] font-semibold text-slate-700">When to turn up (optional, Dhaka time)</span><input type="datetime-local" value={when} onChange={(event) => setWhen(event.target.value)} className={field} /></label>
            <label className="block"><span className="text-[11px] font-semibold text-slate-700">Meeting place (optional)</span><input value={place} onChange={(event) => setPlace(event.target.value)} maxLength={200} placeholder="For example the north gate" className={field} /></label>
          </div>
          {assign.error && <p role="alert" className="text-xs font-medium text-rose-600">{assign.error.message}</p>}
          <div className="flex justify-end gap-2"><Button type="button" variant="secondary" className="min-h-9" onClick={() => setOpen(false)}>Cancel</Button><Button type="button" className="min-h-9" disabled={assign.busy} onClick={send}>{assign.busy ? <LoaderCircle size={15} className="animate-spin" /> : null}Ask them to help</Button></div>
        </div>
      )}
    </li>
  )
}

function Assignments({ items, onChanged }) {
  const act = useAction()
  const [busyId, setBusyId] = useState(null)
  async function run(id, path, body) {
    setBusyId(id)
    await act.run(() => api.post(`/volunteer-assignments/${id}/${path}`, body))
    setBusyId(null)
    onChanged()
  }
  if (items.length === 0) return <p className="px-5 py-8 text-center text-sm text-slate-500">No volunteers assigned here yet.</p>
  return (
    <>
      <ul className="divide-y divide-slate-100">
        {items.map((item) => {
          const status = ASSIGNMENT_STATUS[item.status]
          const actions = assignmentActions(item)
          return (
            <li key={item.id} className="px-4 py-3">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <p className="min-w-0 truncate text-sm font-semibold text-slate-900">{item.volunteer_name}{item.task_title ? <span className="font-normal text-slate-500"> · {item.task_title}</span> : null}</p>
                <Badge tone={status.tone}>{status.label}</Badge>
              </div>
              <p className="mt-0.5 text-[11px] text-slate-500">Asked {formatShortDate(item.created_at)} by {item.assigned_by}{item.status === 'completed' ? ` · ${item.contributed ? 'contributed' : 'did not contribute'}` : ''}</p>
              {describeWhen(item.starts_at, item.meeting_place) && <p className="mt-0.5 text-xs font-medium text-slate-700">{describeWhen(item.starts_at, item.meeting_place)}</p>}
              {(actions.complete || actions.cancel) && (
                <div className="mt-2 flex flex-wrap gap-2">
                  {actions.complete && <><Button type="button" className="min-h-8 px-3 text-xs" disabled={busyId === item.id} onClick={() => run(item.id, 'complete', { contributed: true })}>Contributed</Button><Button type="button" variant="secondary" className="min-h-8 px-3 text-xs" disabled={busyId === item.id} onClick={() => run(item.id, 'complete', { contributed: false })}>Did not contribute</Button></>}
                  {actions.cancel && <Button type="button" variant="ghost" className="min-h-8 px-3 text-xs" disabled={busyId === item.id} onClick={() => run(item.id, 'cancel')}>Cancel</Button>}
                </div>
              )}
            </li>
          )
        })}
      </ul>
      {act.error && <p role="alert" className="px-4 pb-3 text-xs font-medium text-rose-600">{act.error.message}</p>}
    </>
  )
}

/** The project manager's side: pick a lake, see approved volunteers who can work there, assign one, and confirm the work. */
export function ManagerVolunteers() {
  const { sites, tasks, can } = useApp()
  const [siteId, setSiteId] = useState(sites[0]?.id ?? '')
  const candidates = useLoad(() => (siteId ? api.get(`/sites/${encodeURIComponent(siteId)}/volunteers`) : Promise.resolve([])), siteId)
  const assignments = useLoad(() => (siteId ? api.get(`/volunteer-assignments?site_id=${encodeURIComponent(siteId)}`) : Promise.resolve([])), siteId)
  const open = useMemo(() => tasks.filter((task) => task.siteId === siteId && !isTaskClosed(task)), [tasks, siteId])
  const canAssign = can('volunteer.assign')
  const refresh = () => { void candidates.reload(); void assignments.reload() }

  return (
    <div className="space-y-4">
      <label className="block max-w-sm"><span className="text-xs font-semibold text-slate-700">Lake</span>
        <select value={siteId} onChange={(event) => setSiteId(event.target.value)} className="mt-1.5 h-10 w-full rounded-lg border border-slate-200 bg-white px-3 text-base text-slate-800 outline-none focus:border-brand-400 sm:text-sm">{sites.map((site) => <option key={site.id} value={site.id}>{site.name}</option>)}</select>
      </label>
      <div className="grid grid-cols-[minmax(0,1fr)] gap-4 lg:grid-cols-2">
        <section aria-label="Available volunteers" className={card}>
          <h2 className="px-4 pt-4 text-sm font-semibold text-slate-900">Volunteers who can work here</h2>
          <p className="px-4 pb-2 text-xs text-slate-500">Only people the admin has added, and who marked this lake. Available ones come first.</p>
          {candidates.loading && !candidates.data ? <div className="m-4 h-24 animate-pulse rounded-lg bg-slate-100" /> : candidates.error ? <p role="alert" className="px-4 pb-4 text-xs text-rose-600">{candidates.error}</p> : (candidates.data ?? []).length === 0 ? <p className="px-5 py-8 text-center text-sm text-slate-500">No approved volunteer has marked this lake yet.</p> : (
            <ul className="divide-y divide-slate-100">{candidates.data.map((person) => canAssign ? <Candidate key={person.id} person={person} siteId={siteId} tasks={open} onAssigned={refresh} /> : <li key={person.id} className="px-4 py-3 text-sm">{person.name}</li>)}</ul>
          )}
        </section>
        <section aria-label="Assignments" className={card}>
          <h2 className="px-4 pt-4 text-sm font-semibold text-slate-900">Assigned here</h2>
          <p className="px-4 pb-2 text-xs text-slate-500">After the work, say whether the volunteer contributed. That is what earns them a certificate.</p>
          {assignments.loading && !assignments.data ? <div className="m-4 h-24 animate-pulse rounded-lg bg-slate-100" /> : <Assignments items={assignments.data ?? []} onChanged={refresh} />}
        </section>
      </div>
    </div>
  )
}
