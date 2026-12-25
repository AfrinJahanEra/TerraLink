import { Check, Copy, LoaderCircle, Video, X } from 'lucide-react'
import { useEffect, useRef, useState } from 'react'
import { apiMode } from '@/shared/services/api'
import { getGoogleCalendarConfiguration, prepareGoogleSignIn } from '@/shared/services/calendar'
import { formatLongDate, formatTimeRange } from '@/store/automation/taskEmails'
import { cn } from '@/shared/utils/cn'
import { todayInDhaka } from '@/shared/utils/dates'
import { isFieldCoordinator } from '@/domain/tasks'
import { Button } from '@/shared/components/Button'

const inputClass = 'mt-1 h-10 w-full rounded-lg border border-slate-200 bg-white px-3 text-base text-slate-700 outline-none focus:border-brand-400 focus:ring-2 focus:ring-brand-100 sm:text-xs'
const label = 'text-[11px] font-semibold text-slate-700'
const EMAIL = /^[^\s@]+@[^\s@]+\.[^\s@]+$/
const GOOGLE_BLUE = 'bg-[#1a73e8] hover:bg-[#1765cc]'

function nextHalfHour() {
  const now = new Date(Date.now() + 60 * 60_000)
  now.setMinutes(now.getMinutes() < 30 ? 30 : 60, 0, 0)
  return `${String(now.getHours()).padStart(2, '0')}:${String(now.getMinutes()).padStart(2, '0')}`
}

const sameEmail = (a, b) => a.toLowerCase() === b.toLowerCase()

/** A team member to tap in or out of the meeting. */
function PersonChip({ member, selected, onToggle }) {
  return (
    <button type="button" aria-pressed={selected} onClick={onToggle} className={cn('inline-flex h-9 items-center gap-2 rounded-full pl-1 pr-3.5 text-xs font-medium transition-colors', selected ? 'bg-brand-700 text-white' : 'bg-slate-100 text-slate-700 hover:bg-slate-200')}>
      <span className={cn('grid size-7 place-items-center rounded-full text-[10px] font-bold', selected ? 'bg-white/15' : 'bg-white text-slate-600')}>{selected ? <Check size={13} /> : member.initials}</span>
      {member.name}
    </button>
  )
}

/**
 * A Google Meet meeting from the manager's Google account. The people picked get an email with the link, and the meeting
 * goes into their Google Calendar and the manager's. `request` prefills it: { task, site, title, agenda, guests }.
 * `members` are the team members who can be picked (not the manager, who is always in it).
 */
export function MeetingModal({ request, members = [], onClose, onCreate }) {
  const { task, site } = request
  const [guests, setGuests] = useState(request.guests ?? [])
  const [draft, setDraft] = useState('')
  const [note, setNote] = useState('')
  const googleReady = getGoogleCalendarConfiguration().configured
  // With the TerraLink server a meeting needs no Google account: it is saved and everyone is emailed the time, with a video link only when Google made one.
  const canSchedule = googleReady || apiMode
  const [form, setForm] = useState({
    title: request.title ?? (task ? `${task.id} · ${task.title}` : site ? `${site.name} meeting` : 'Team meeting'),
    date: todayInDhaka(),
    startTime: nextHalfHour(),
    durationMinutes: 30,
    agenda: request.agenda ?? (task ? `Progress on ${task.title.toLowerCase()} at ${task.site}, blockers, and next steps.` : ''),
  })
  const [state, setState] = useState({ status: 'idle', error: '', result: null })
  const [copied, setCopied] = useState(false)
  // With the TerraLink server the link emails go out after saving: follow them until each is sent or has failed.
  const [round, setRound] = useState(0)
  const follow = state.result?.follow
  const lines = useRef([])
  useEffect(() => { lines.current = state.result?.logs ?? [] }, [state.result])

  useEffect(() => {
    if (!follow) return undefined
    let stopped = false
    let tries = 0
    let timer = 0
    async function check() {
      tries += 1
      const rows = await follow(lines.current).catch(() => null)
      if (stopped) return
      if (rows) setState((current) => ({ ...current, result: { ...current.result, logs: rows } }))
      if (tries < 15 && (!rows || rows.some((log) => log.status === 'Queued'))) timer = window.setTimeout(check, 2000)
    }
    timer = window.setTimeout(check, 1500)
    return () => { stopped = true; window.clearTimeout(timer) }
    // Starts again after "Send again" (round).
  }, [follow, round])

  async function sendAgain() {
    try {
      await state.result.resend()
      setState((current) => ({ ...current, error: '', result: { ...current.result, logs: current.result.logs.map((log) => (log.status === 'Failed' ? { ...log, status: 'Queued', detail: '' } : log)) } }))
      setRound((current) => current + 1)
    } catch (error) {
      setState((current) => ({ ...current, error: error instanceof Error ? error.message : 'The emails could not be sent again.' }))
    }
  }

  const people = members.filter((member) => member.email)
  const groups = [
    { label: 'Field team', list: people.filter(isFieldCoordinator) },
    { label: 'Office', list: people.filter((member) => !isFieldCoordinator(member)) },
  ].filter((group) => group.list.length)
  // Picked by person: two members can share an address, but each is picked on their own.
  const isPicked = (member) => guests.some((guest) => sameEmail(guest.email, member.email) && (!guest.name || guest.name === member.name))
  const picked = (email) => guests.some((guest) => sameEmail(guest.email, email))
  const others = guests.filter((guest) => !people.some((member) => sameEmail(member.email, guest.email)))

  useEffect(() => {
    void prepareGoogleSignIn()
    const onKey = (event) => { if (event.key === 'Escape') onClose() }
    window.addEventListener('keydown', onKey)
    return () => window.removeEventListener('keydown', onKey)
  }, [onClose])

  function toggle(member) {
    const isMember = (guest) => sameEmail(guest.email, member.email) && (!guest.name || guest.name === member.name)
    setGuests((current) => (current.some(isMember) ? current.filter((guest) => !isMember(guest)) : [...current, { name: member.name, email: member.email }]))
    setState((current) => ({ ...current, error: '' }))
    setNote('')
  }

  function addGuests(text) {
    const found = text.split(/[\s,;]+/).map((item) => item.trim()).filter(Boolean)
    const valid = found.filter((email) => EMAIL.test(email))
    if (valid.length) setGuests((current) => [...current, ...valid.filter((email) => !current.some((guest) => sameEmail(guest.email, email))).map((email) => ({ name: people.find((member) => sameEmail(member.email, email))?.name ?? '', email }))])
    setDraft(found.filter((email) => !EMAIL.test(email)).join(' '))
    // A teammate's address ticks their name instead of adding a second entry; say so, or it looks like nothing happened.
    const team = people.filter((member) => valid.some((email) => sameEmail(email, member.email))).map((member) => member.name)
    setNote(team.length ? `${team.join(', ')} ${team.length === 1 ? 'is' : 'are'} on the team, so ticked above.` : '')
  }

  async function submit(event) {
    event.preventDefault()
    // An email still being typed counts too.
    const typed = [...new Set(draft.split(/[\s,;]+/).filter((email) => EMAIL.test(email) && !picked(email)))]
    if (draft.trim()) addGuests(draft)
    // One invitation per address.
    const all = [...guests, ...typed.map((email) => ({ name: '', email }))].filter((guest, index, list) => list.findIndex((item) => sameEmail(item.email, guest.email)) === index)
    if (!all.length) return setState({ status: 'idle', error: 'Choose at least one person.', result: null })
    if (!form.title.trim()) return setState({ status: 'idle', error: 'Give the meeting a title.', result: null })
    if (!form.date || !form.startTime) return setState({ status: 'idle', error: 'Choose the date and time.', result: null })
    setState({ status: 'working', error: '', result: null })
    try {
      const result = await onCreate({ ...form, title: form.title.trim(), agenda: form.agenda.trim(), guests: all })
      setState({ status: 'done', error: '', result })
    } catch (error) {
      setState({ status: 'idle', error: error instanceof Error ? error.message : 'The meeting could not be created.', result: null })
    }
  }

  async function copyLink() {
    await navigator.clipboard?.writeText(state.result.meetUrl).catch(() => undefined)
    setCopied(true)
  }

  const set = (key) => (event) => setForm((current) => ({ ...current, [key]: key === 'durationMinutes' ? Number(event.target.value) : event.target.value }))

  return (
    <div className="fixed inset-0 z-[1100] grid place-items-center overflow-hidden bg-slate-950/55 p-4 backdrop-blur-sm" role="dialog" aria-modal="true" aria-labelledby="meeting-title">
      <button type="button" className="absolute inset-0 cursor-default" onClick={onClose} aria-label="Close" tabIndex={-1} />
      <div className="animate-fade-in relative z-10 flex max-h-full w-full max-w-lg flex-col overflow-hidden rounded-2xl bg-white shadow-pop">
        <header className="flex shrink-0 items-center gap-3 px-5 pb-1 pt-4">
          <div className="min-w-0 flex-1">
            <h2 id="meeting-title" className="text-sm font-semibold text-slate-900">New meeting</h2>
            {(task || site) && <p className="truncate text-[11px] text-slate-500">{task ? `${task.id} · ${task.site}` : site.name}</p>}
          </div>
          <button type="button" onClick={onClose} aria-label="Close" className="grid size-8 place-items-center rounded-lg text-slate-500 hover:bg-slate-100"><X size={17} /></button>
        </header>

        {state.status === 'done' ? (
          <div className="thin-scroll space-y-4 overflow-y-auto p-5 pt-3">
            <div className="text-center">
              <span className="mx-auto grid size-11 place-items-center rounded-full bg-green-600 text-white"><Check size={22} /></span>
              <p className="mt-3 text-sm font-semibold text-slate-900">Meeting created</p>
              <p className="mt-1 text-xs text-slate-500">{formatLongDate(form.date)} · {formatTimeRange(form.date, form.startTime, form.durationMinutes)}</p>
            </div>
            <div className="flex items-center gap-2 rounded-lg border border-slate-200 p-2 pl-3">
              <Video size={15} className="shrink-0 text-[#1a73e8]" />
              {state.result.meetUrl
                ? <a href={state.result.meetUrl} target="_blank" rel="noreferrer" className="min-w-0 flex-1 truncate text-xs font-semibold text-[#1a73e8] hover:underline">{state.result.meetUrl}</a>
                : <span className="min-w-0 flex-1 text-xs text-slate-600">No video link: everyone is emailed the date, time and agenda.</span>}
              <button type="button" onClick={copyLink} className="inline-flex h-8 items-center gap-1 rounded-md bg-slate-100 px-2.5 text-[11px] font-semibold text-slate-700 hover:bg-slate-200">{copied ? <Check size={13} /> : <Copy size={13} />}{copied ? 'Copied' : 'Copy'}</button>
            </div>
            <ul className="divide-y divide-slate-100 rounded-lg border border-slate-200">
              {state.result.logs.map((log) => (
                <li key={log.id} className="flex items-center gap-3 px-3 py-2 text-xs">
                  <span className="min-w-0 flex-1 truncate text-slate-700">{log.recipient}</span>
                  <span title={log.detail || undefined} className={cn('shrink-0 text-[11px] font-semibold', log.status === 'Sent' ? 'text-green-700' : log.status === 'Queued' ? 'text-slate-500' : 'text-rose-600')}>{log.status === 'Sent' ? 'Invited' : log.status === 'Queued' ? 'Sending…' : 'Email not sent'}</span>
                </li>
              ))}
            </ul>
            {state.result.resend && state.result.logs.some((log) => log.status === 'Failed') && (
              <div className="space-y-1.5 text-center">
                <p className="text-[11px] leading-4 text-rose-600">{state.result.logs.find((log) => log.status === 'Failed').detail}</p>
                <Button type="button" variant="secondary" onClick={sendAgain}>Send again to those it missed</Button>
              </div>
            )}
            {state.error && <p role="alert" className="text-center text-[11px] font-medium text-rose-600">{state.error}</p>}
            {state.result.meetUrl && <p className="text-center text-[11px] text-slate-500">In your Google Calendar and theirs</p>}
            <div className="flex gap-2">
              {state.result.meetUrl && <Button as="a" href={state.result.meetUrl} target="_blank" rel="noreferrer" className={cn('flex-1', GOOGLE_BLUE)}><Video size={15} />Join now</Button>}
              <Button type="button" variant="secondary" onClick={onClose}>Done</Button>
            </div>
          </div>
        ) : (
          <form onSubmit={submit} noValidate className="flex min-h-0 flex-col">
            <div className="thin-scroll space-y-4 overflow-y-auto p-5 pt-3">
              <fieldset>
                <legend className={label}>People</legend>
                <div className="mt-1.5 space-y-3">
                  {groups.map(({ label: groupLabel, list }) => (
                    <div key={groupLabel}>
                      <p className="text-[11px] text-slate-400">{groupLabel}</p>
                      <div className="mt-1 flex flex-wrap gap-1.5">
                        {list.map((member) => <PersonChip key={member.id} member={member} selected={isPicked(member)} onToggle={() => toggle(member)} />)}
                      </div>
                    </div>
                  ))}
                  <div className="flex min-h-10 flex-wrap items-center gap-1.5 rounded-lg border border-slate-200 px-2 py-1.5 focus-within:border-brand-400 focus-within:ring-2 focus-within:ring-brand-100">
                    {others.map((guest) => (
                      <span key={guest.email} className="inline-flex max-w-full items-center gap-1 rounded-full bg-slate-100 py-0.5 pl-2.5 pr-1 text-[11px] font-medium text-slate-700">
                        <span className="truncate">{guest.email}</span>
                        <button type="button" onClick={() => setGuests((current) => current.filter((item) => item.email !== guest.email))} aria-label={`Remove ${guest.email}`} className="grid size-5 place-items-center rounded-full text-slate-500 hover:bg-slate-200"><X size={11} /></button>
                      </span>
                    ))}
                    <input
                      value={draft}
                      onChange={(event) => setDraft(event.target.value)}
                      onKeyDown={(event) => { if (['Enter', ',', ' '].includes(event.key) && draft.trim()) { event.preventDefault(); addGuests(draft) } if (event.key === 'Backspace' && !draft && others.length) setGuests((current) => current.filter((guest) => guest.email !== others.at(-1).email)) }}
                      onBlur={() => draft.trim() && addGuests(draft)}
                      placeholder="Other email"
                      aria-label="Other email"
                      className="h-7 min-w-[140px] flex-1 border-0 px-1 text-base text-slate-700 outline-none sm:text-xs"
                    />
                  </div>
                  {note && <p role="status" className="text-[11px] font-medium text-brand-700">{note}</p>}
                </div>
              </fieldset>
              <label className="block"><span className={label}>Title</span><input value={form.title} onChange={set('title')} className={inputClass} /></label>
              <div className="grid grid-cols-2 gap-3 sm:grid-cols-3">
                <label className="col-span-2 block sm:col-span-1"><span className={label}>Date</span><input type="date" min={todayInDhaka()} value={form.date} onChange={set('date')} className={inputClass} /></label>
                <label className="block"><span className={label}>Start</span><input type="time" value={form.startTime} onChange={set('startTime')} className={inputClass} /></label>
                <label className="block"><span className={label}>Length</span><select value={form.durationMinutes} onChange={set('durationMinutes')} className={inputClass}>{[15, 30, 45, 60, 90, 120].map((minutes) => <option key={minutes} value={minutes}>{minutes} min</option>)}</select></label>
              </div>
              <label className="block"><span className={label}>Agenda <span className="font-normal text-slate-400">(optional)</span></span><textarea value={form.agenda} onChange={set('agenda')} rows={2} className={cn(inputClass, 'h-auto resize-none py-2 leading-5')} /></label>
              {!googleReady && <p role="alert" className="rounded-lg bg-amber-50 px-3 py-2 text-[11px] font-medium leading-4 text-amber-800">{apiMode ? 'Google Calendar is not set up, so there will be no video link. Everyone you pick is still emailed the date, time and agenda.' : 'Google Calendar is not set up, so a Meet link can’t be made yet. Add VITE_GOOGLE_CLIENT_ID to app/.env.local and restart the app.'}</p>}
              {state.error && <p role="alert" className="rounded-lg bg-rose-50 px-3 py-2 text-[11px] font-medium text-rose-700">{state.error}</p>}
            </div>
            <footer className="flex shrink-0 items-center gap-2 border-t border-slate-100 px-5 py-3">
              <span className="mr-auto text-[11px] text-slate-500">{guests.length ? `${guests.length} invited` : ''}</span>
              <Button type="button" variant="secondary" onClick={onClose} className="h-9 min-h-9">Cancel</Button>
              <Button type="submit" disabled={!canSchedule || state.status === 'working'} className={cn('h-9 min-h-9', GOOGLE_BLUE)}>{state.status === 'working' ? <LoaderCircle size={15} className="animate-spin" /> : <Video size={15} />}{state.status === 'working' ? 'Creating…' : googleReady ? 'Create meeting' : 'Schedule meeting'}</Button>
            </footer>
          </form>
        )}
      </div>
    </div>
  )
}
