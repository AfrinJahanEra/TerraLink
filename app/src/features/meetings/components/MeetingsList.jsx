import { CalendarDays, Pencil, Video, XCircle } from 'lucide-react'
import { useState } from 'react'
import { Button } from '@/shared/components/Button'
import { cn } from '@/shared/utils/cn'
import { todayInDhaka } from '@/shared/utils/dates'
import { formatLongDate, formatTimeRange } from '@/store/automation/taskEmails'

const field = 'h-9 rounded-lg border border-slate-200 bg-white px-2.5 text-xs text-slate-700 outline-none focus:border-brand-400'

/** One meeting: when, who, the link, and (for the manager) Change and Cancel. Both ask the server to tell everyone invited. */
function MeetingRow({ meeting, canManage, onChange, onCancel }) {
  const [mode, setMode] = useState('') // '' | 'change' | 'cancel'
  const [form, setForm] = useState({ date: meeting.date, startTime: meeting.startTime, durationMinutes: meeting.durationMinutes })
  const [reason, setReason] = useState('')
  const [busy, setBusy] = useState(false)
  const cancelled = meeting.status === 'cancelled'
  const invited = (meeting.guests?.length ?? 0) + (meeting.attendeeIds?.length ?? 0)

  async function run(action) {
    setBusy(true)
    const worked = await action()
    setBusy(false)
    if (worked !== false) setMode('')
  }

  return (
    <li className={cn('px-4 py-3', cancelled && 'bg-slate-50/70')}>
      <div className="flex flex-wrap items-center gap-x-3 gap-y-1">
        <p className={cn('min-w-0 flex-1 truncate text-sm font-semibold text-slate-900', cancelled && 'text-slate-500 line-through')}>{meeting.title}</p>
        {cancelled && <span className="rounded-full bg-slate-200 px-2 py-0.5 text-[10px] font-bold uppercase tracking-wider text-slate-600">Cancelled</span>}
      </div>
      <p className="mt-0.5 text-xs text-slate-600">
        {formatLongDate(meeting.date)} · {formatTimeRange(meeting.date, meeting.startTime, meeting.durationMinutes)} · {invited} invited
        {meeting.meetUrl && !cancelled && <> · <a href={meeting.meetUrl} target="_blank" rel="noreferrer" className="inline-flex items-center gap-1 font-semibold text-[#1a73e8] hover:underline"><Video size={12} />Meet link</a></>}
      </p>
      {cancelled && meeting.cancelReason && <p className="mt-0.5 text-xs text-slate-500">Reason: {meeting.cancelReason}</p>}

      {canManage && !cancelled && !mode && (
        <div className="mt-2 flex gap-2">
          <button type="button" onClick={() => setMode('change')} className="inline-flex h-8 items-center gap-1.5 rounded-lg border border-slate-200 px-3 text-xs font-semibold text-slate-700 hover:bg-slate-50"><Pencil size={12} />Change</button>
          <button type="button" onClick={() => setMode('cancel')} className="inline-flex h-8 items-center gap-1.5 rounded-lg px-3 text-xs font-semibold text-rose-700 hover:bg-rose-50"><XCircle size={13} />Cancel meeting</button>
        </div>
      )}

      {mode === 'change' && (
        <form onSubmit={(event) => { event.preventDefault(); run(() => onChange(meeting.id, form)) }} className="mt-2 flex flex-wrap items-end gap-2">
          <label className="text-[11px] font-semibold text-slate-600">Date<input type="date" min={todayInDhaka()} value={form.date} onChange={(event) => setForm({ ...form, date: event.target.value })} required className={cn(field, 'mt-1 block')} /></label>
          <label className="text-[11px] font-semibold text-slate-600">Start<input type="time" value={form.startTime} onChange={(event) => setForm({ ...form, startTime: event.target.value })} required className={cn(field, 'mt-1 block')} /></label>
          <label className="text-[11px] font-semibold text-slate-600">Length
            <select value={form.durationMinutes} onChange={(event) => setForm({ ...form, durationMinutes: Number(event.target.value) })} className={cn(field, 'mt-1 block')}>{[15, 30, 45, 60, 90, 120].map((minutes) => <option key={minutes} value={minutes}>{minutes} min</option>)}</select>
          </label>
          <Button type="submit" disabled={busy} className="h-9 px-3 text-xs">{busy ? 'Saving…' : 'Save and tell everyone'}</Button>
          <Button type="button" variant="ghost" onClick={() => setMode('')} className="h-9 px-3 text-xs">Keep it</Button>
        </form>
      )}

      {mode === 'cancel' && (
        <form onSubmit={(event) => { event.preventDefault(); run(() => onCancel(meeting.id, reason)) }} className="mt-2 flex flex-col gap-2 sm:flex-row">
          <input value={reason} onChange={(event) => setReason(event.target.value)} maxLength={300} aria-label="Why the meeting is cancelled" placeholder="Why? (optional, everyone invited is told)" className={cn(field, 'min-w-0 flex-1')} />
          <Button type="submit" disabled={busy} className="h-9 bg-rose-600 px-3 text-xs hover:bg-rose-700">{busy ? 'Cancelling…' : 'Cancel the meeting'}</Button>
          <Button type="button" variant="ghost" onClick={() => setMode('')} className="h-9 px-3 text-xs">Keep it</Button>
        </form>
      )}
    </li>
  )
}

/** Meetings that are coming up (and those cancelled lately), so a manager can see them, move them, or call them off. */
export function MeetingsList({ meetings, canManage, onChange, onCancel }) {
  const today = todayInDhaka()
  const shown = meetings
    .filter((meeting) => meeting.date >= today)
    .sort((a, b) => `${a.date} ${a.startTime}`.localeCompare(`${b.date} ${b.startTime}`))
  if (!shown.length) return null
  return (
    <section aria-label="Meetings">
      <h2 className="flex items-center gap-2 text-sm font-semibold text-slate-900"><CalendarDays size={15} className="text-slate-500" />Upcoming meetings<span className="text-xs font-medium text-slate-500">{shown.length}</span></h2>
      <ul className="mt-3 divide-y divide-slate-100 overflow-hidden rounded-xl border border-slate-200 bg-white shadow-card">
        {shown.map((meeting) => <MeetingRow key={meeting.id} meeting={meeting} canManage={canManage} onChange={onChange} onCancel={onCancel} />)}
      </ul>
    </section>
  )
}
