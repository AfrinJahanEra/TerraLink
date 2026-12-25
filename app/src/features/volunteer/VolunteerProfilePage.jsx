import { Check, Circle, LoaderCircle, Send } from 'lucide-react'
import { useState } from 'react'
import { Link, useNavigate } from 'react-router-dom'
import { VOLUNTEER_STATUS, canAsk, formProgress, missingFromDraft, nextMilestone, sitesBody, withChoice } from '@/domain/volunteer'
import { Badge } from '@/shared/components/Badge'
import { Button } from '@/shared/components/Button'
import { api, session } from '@/shared/services/api'
import { cn } from '@/shared/utils/cn'
import { useAction, useLoad } from './useLoad'

const card = 'rounded-2xl border border-slate-200 bg-white p-4 shadow-card sm:p-5'
const field = 'mt-1.5 h-10 w-full rounded-lg border border-slate-200 bg-white px-3 text-base text-slate-800 outline-none focus:border-brand-400 focus:ring-2 focus:ring-brand-100 sm:text-sm'
const label = 'text-xs font-semibold text-slate-700'
const KINDS = [['available', 'Available'], ['interested', 'Interested']]

const draftOf = (form) => ({
  phone: form.phone ?? '', district: form.district ?? '', area: form.area ?? '',
  has_experience: form.has_experience, experience: form.experience ?? '',
})
const same = (a, b) => ['phone', 'district', 'area', 'has_experience', 'experience'].every((key) => (a[key] ?? '') === (b[key] ?? ''))

/** One lake: not marked, available, or interested. Marking saves at once. */
function LakeRow({ site, choice, disabled, onChange }) {
  return (
    <li className="flex flex-wrap items-center justify-between gap-2 py-2.5">
      <div className="min-w-0"><p className="truncate text-sm font-medium text-slate-900">{site.name}</p><p className="truncate text-[11px] text-slate-500">{site.location}</p></div>
      <div role="group" aria-label={`${site.name}: when can you work here?`} className="flex shrink-0 gap-1 rounded-lg bg-slate-100 p-1">
        {KINDS.map(([kind, text]) => (
          <button key={kind} type="button" disabled={disabled} aria-pressed={choice?.kind === kind} onClick={() => onChange(choice?.kind === kind ? null : kind)} className={cn('h-8 rounded-md px-3 text-xs font-semibold transition disabled:opacity-50', choice?.kind === kind ? 'bg-brand-700 text-white shadow-sm' : 'text-slate-600 hover:bg-white')}>{text}</button>
        ))}
      </div>
    </li>
  )
}

/**
 * The volunteer's form (where they live, earlier volunteering, the lakes they can work at) and the button that sends it
 * to the admin. The button asks them to finish the form first, and says what is missing.
 */
export function VolunteerProfilePage() {
  const form = useLoad(() => api.get('/me/volunteer'))
  if (form.loading && !form.data) return <div className="h-64 animate-pulse rounded-2xl bg-slate-200/60" />
  if (!form.data) return <p role="alert" className="rounded-2xl border border-rose-200 bg-rose-50 px-5 py-4 text-sm text-rose-700">{form.error || 'Your details could not be loaded.'}</p>
  // The form starts from what the server holds; it is not rebuilt when the server's copy is refreshed after a change.
  return <ProfileForm form={form} />
}

/**
 * "Delete my account": what identifies the volunteer is removed (phone, area, lakes, requests), open offers are cancelled, and they
 * are signed out for good. Certificates they earned stay as a record of the work, without their name.
 */
function DeleteAccount() {
  const navigate = useNavigate()
  const [asking, setAsking] = useState(false)
  const [state, setState] = useState({ busy: false, problem: '' })

  async function confirm() {
    setState({ busy: true, problem: '' })
    try {
      await api.delete('/me/volunteer')
      await session.signOut()
      navigate('/', { replace: true })
    } catch (error) {
      setState({ busy: false, problem: error instanceof Error ? error.message : 'The account could not be deleted. Try again.' })
    }
  }

  return (
    <section aria-label="Delete my account" className={card}>
      <h2 className="text-sm font-semibold text-slate-900">Delete my account</h2>
      {asking ? (
        <>
          <p className="mt-2 text-xs leading-5 text-slate-600">This removes your details and cancels any open offers, and you are signed out. It cannot be undone. Certificates you earned stay, without your name.</p>
          {state.problem && <p role="alert" className="mt-2 text-xs font-medium text-rose-600">{state.problem}</p>}
          <div className="mt-3 flex gap-2">
            <Button type="button" disabled={state.busy} onClick={confirm} className="bg-rose-600 hover:bg-rose-700">{state.busy ? 'Deleting…' : 'Yes, delete my account'}</Button>
            <Button type="button" variant="secondary" disabled={state.busy} onClick={() => setAsking(false)}>Keep it</Button>
          </div>
        </>
      ) : (
        <Button type="button" variant="secondary" className="mt-3 w-full" onClick={() => setAsking(true)}>Delete my account…</Button>
      )}
    </section>
  )
}

function ProfileForm({ form }) {
  const sites = useLoad(() => api.get('/public/sites'))
  const save = useAction()
  const ask = useAction()
  const lakes = useAction()
  const [draft, setDraft] = useState(() => draftOf(form.data))
  const data = form.data

  const status = VOLUNTEER_STATUS[data.status]
  // The checklist follows what is on screen, saved or not; the server checks again when the request is sent.
  const live = { ...data, missing: missingFromDraft(draft, data.sites) }
  const progress = formProgress(live)
  const dirty = !same(draft, draftOf(data))
  const set = (key) => (event) => setDraft((current) => ({ ...current, [key]: event.target.value }))
  const editable = data.status !== 'suspended'
  const milestone = nextMilestone(data.tasks_contributed)

  async function saveDetails() {
    const result = await save.run(() => api.patch('/me/volunteer', {
      phone: draft.phone, district: draft.district, area: draft.area, has_experience: draft.has_experience,
      experience: draft.has_experience ? draft.experience : '',
    }))
    if (result && result !== true) { form.setData(result); setDraft(draftOf(result)) }
    return result
  }

  async function sendRequest() {
    if (dirty && !(await saveDetails())) return
    const result = await ask.run(() => api.post('/me/volunteer/request'))
    if (result && result !== true) form.setData(result)
  }

  async function chooseLake(siteId, kind) {
    const chosen = withChoice(data.sites, siteId, kind)
    const result = await lakes.run(() => api.put('/me/volunteer/sites', sitesBody(chosen)))
    if (result && result !== true) form.setData(result)
  }

  return (
    <div className="animate-fade-in space-y-4 pb-8">
      <header>
        <h1 className="text-xl font-bold tracking-tight text-slate-950 sm:text-2xl">My volunteer details</h1>
        <div className="mt-2 flex flex-wrap items-center gap-2"><Badge tone={status.tone}>{status.label}</Badge><span className="text-sm text-slate-600">{status.volunteer}</span></div>
      </header>

      {data.status === 'rejected' && data.review_note && (
        <p role="status" className="rounded-xl border border-rose-200 bg-rose-50 px-4 py-3 text-sm leading-6 text-rose-800"><strong className="font-semibold">A note from the admin:</strong> {data.review_note}</p>
      )}
      {data.status === 'approved' && (
        <section aria-label="Your contributions" className={card}>
          <p className="text-3xl font-black tabular-nums tracking-tight text-slate-950">{data.tasks_contributed}<span className="ml-2 text-sm font-semibold text-slate-500">{data.tasks_contributed === 1 ? 'contribution' : 'contributions'}</span></p>
          <p className="mt-1 text-xs text-slate-500">{milestone ? `${milestone.remaining} more for your ${milestone.goal}-contribution certificate.` : 'You have reached every milestone. Thank you.'} Each contribution earns its own <Link to="/volunteer/certificates" className="font-semibold text-brand-700 hover:underline">certificate</Link>.</p>
        </section>
      )}

      <div className="grid grid-cols-[minmax(0,1fr)] gap-4 lg:grid-cols-[minmax(0,1.5fr)_minmax(260px,1fr)]">
        <div className="min-w-0 space-y-4">
          <section aria-label="About you" className={card}>
            <h2 className="text-sm font-semibold text-slate-900">About you</h2>
            <div className="mt-3 grid gap-3 sm:grid-cols-2">
              <label className="block"><span className={label}>Phone number</span><input value={draft.phone} onChange={set('phone')} inputMode="tel" autoComplete="tel" placeholder="01XXXXXXXXX" disabled={!editable} className={field} /></label>
              <label className="block"><span className={label}>District where you live</span><input value={draft.district} onChange={set('district')} placeholder="For example Dhaka" disabled={!editable} className={field} /></label>
              <label className="block sm:col-span-2"><span className={label}>Area or neighbourhood</span><input value={draft.area} onChange={set('area')} placeholder="For example Mirpur 10" disabled={!editable} className={field} /></label>
            </div>
            <fieldset className="mt-4">
              <legend className={label}>Have you volunteered before?</legend>
              <div className="mt-1.5 flex gap-2">
                {[[true, 'Yes'], [false, 'No, this is new for me']].map(([value, text]) => (
                  <button key={text} type="button" aria-pressed={draft.has_experience === value} disabled={!editable} onClick={() => setDraft((current) => ({ ...current, has_experience: value }))} className={cn('h-9 rounded-lg border px-3.5 text-xs font-semibold transition disabled:opacity-50', draft.has_experience === value ? 'border-brand-600 bg-brand-50 text-brand-800' : 'border-slate-200 text-slate-600 hover:bg-slate-50')}>{text}</button>
                ))}
              </div>
              {draft.has_experience && (
                <label className="mt-3 block"><span className={label}>What did you do, where, and for how long?</span><textarea value={draft.experience} onChange={set('experience')} rows={3} maxLength={2000} disabled={!editable} className={cn(field, 'h-auto resize-none py-2 leading-5')} /></label>
              )}
            </fieldset>
            <div className="mt-4 flex flex-wrap items-center gap-3">
              <Button type="button" variant="secondary" disabled={!dirty || save.busy || !editable} onClick={saveDetails}>{save.busy ? <LoaderCircle size={15} className="animate-spin" /> : null}Save details</Button>
              {!dirty && progress.done > 0 && <span className="text-xs text-slate-500">Saved</span>}
              {save.error && <span role="alert" className="text-xs font-medium text-rose-600">{save.error.message}</span>}
            </div>
          </section>

          <section aria-label="Lakes" className={card}>
            <h2 className="text-sm font-semibold text-slate-900">Lakes you can work at</h2>
            <p className="mt-0.5 text-xs text-slate-500"><strong className="font-semibold text-slate-700">Available</strong> means you can start soon. <strong className="font-semibold text-slate-700">Interested</strong> means you would like to, later. Tap again to remove a lake. You can change this any time, also after you are added.</p>
            {sites.loading && !sites.data ? <div className="mt-3 h-24 animate-pulse rounded-lg bg-slate-100" /> : sites.error ? <p role="alert" className="mt-3 text-xs text-rose-600">{sites.error}</p> : (
              <ul className="mt-2 divide-y divide-slate-100">
                {(sites.data ?? []).map((site) => <LakeRow key={site.id} site={site} choice={data.sites.find((item) => item.site_id === site.id)} disabled={lakes.busy || !editable} onChange={(kind) => chooseLake(site.id, kind)} />)}
              </ul>
            )}
            {lakes.error && <p role="alert" className="mt-2 text-xs font-medium text-rose-600">{lakes.error.message}</p>}
          </section>
        </div>

        <aside className="min-w-0 space-y-4">
          <section aria-label="Send your request" className={card}>
            <h2 className="text-sm font-semibold text-slate-900">Before you send your request</h2>
            <ol className="mt-3 space-y-2">
              {progress.steps.map((step) => (
                <li key={step.id} className="flex items-center gap-2.5 text-sm">
                  <span className={cn('grid size-5 shrink-0 place-items-center rounded-full', step.done ? 'bg-brand-700 text-white' : 'border border-slate-300 text-slate-300')}>{step.done ? <Check size={12} strokeWidth={3} /> : <Circle size={8} />}</span>
                  <span className={step.done ? 'text-slate-700' : 'text-slate-500'}>{step.label}</span>
                </li>
              ))}
            </ol>
            {['draft', 'rejected'].includes(data.status) ? (
              <>
                <Button type="button" className="mt-4 w-full" disabled={ask.busy || save.busy || !canAsk(live)} onClick={sendRequest}>
                  {ask.busy ? <LoaderCircle size={15} className="animate-spin" /> : <Send size={15} />}Send my request to the admin
                </Button>
                {!progress.complete && <p className="mt-2 text-xs leading-5 text-slate-500">Finish the steps above first; the admin sees your details and lakes with the request.</p>}
              </>
            ) : <p className="mt-4 text-xs leading-5 text-slate-500">{status.volunteer}</p>}
            {ask.error && <p role="alert" className="mt-2 text-xs font-medium leading-5 text-rose-600">{ask.error.message}</p>}
          </section>
          <DeleteAccount />
        </aside>
      </div>
    </div>
  )
}
