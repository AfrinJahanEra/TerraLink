import { Plus } from 'lucide-react'
import { useState } from 'react'
import { Link } from 'react-router-dom'
import { cn } from '@/shared/utils/cn'
import { daysUntilDue, dueLabel, isTaskOverdue } from '@/domain/tasks'

const AVAILABILITY = {
  available: { label: 'Available', dot: 'bg-emerald-500' },
  limited: { label: 'Limited', dot: 'bg-amber-500' },
  leave: { label: 'On leave', dot: 'bg-slate-400' },
}

const editButton = 'h-8 shrink-0 rounded-lg px-2.5 text-xs font-semibold text-slate-500 transition-colors hover:bg-slate-100 hover:text-slate-900'

/** Only the server knows who can sign in; the local demo has no accounts, so it shows nothing there. */
function SignInTag({ member }) {
  if (member.canSignIn === undefined) return null
  const text = member.deactivated ? 'Deactivated' : !member.hasLogin ? 'No sign-in' : member.canSignIn ? member.appRole : 'Sign-in off'
  return <span className={cn('rounded-full px-2 py-0.5 text-[10px] font-semibold capitalize', member.canSignIn && !member.deactivated ? 'bg-emerald-50 text-emerald-700' : 'bg-slate-100 text-slate-500')}>{text}</span>
}

function Availability({ value }) {
  const state = AVAILABILITY[value] ?? AVAILABILITY.available
  return <span className="inline-flex items-center gap-1.5 whitespace-nowrap text-xs text-slate-600"><span aria-hidden="true" className={cn('size-1.5 rounded-full', state.dot)} />{state.label}</span>
}

const SHOWN = 3

/** Short due text for a card row: "Today", "Tomorrow", "14 Oct", or "5d late". */
function dueText(task) {
  const days = daysUntilDue(task.dueDate)
  if (days === null) return task.due
  return days < 0 ? `${-days}d late` : dueLabel(task.dueDate)
}

/** One bar segment for each task the person can hold: teal for a task, amber above their limit, grey while free. */
function WorkloadBar({ count, capacity }) {
  const slots = Math.max(capacity, count, 1)
  return (
    <div aria-hidden="true" className="mt-2 flex gap-1">
      {Array.from({ length: slots }, (_, index) => (
        <span key={index} className={cn('h-2 flex-1 rounded-full', index < Math.min(count, capacity) ? 'bg-brand-600' : index < count ? 'bg-amber-400' : 'bg-slate-100')} />
      ))}
    </div>
  )
}

/**
 * A field coordinator: who they are, how full their plate is against their limit, their open tasks (soonest first)
 * and a shortcut to give them a new one.
 */
export function CrewCard({ member, tasks, canEdit, canAssign, onEdit }) {
  const [expanded, setExpanded] = useState(false)
  const capacity = Math.max(Number(member.capacity) || 0, 0)
  // The admin is not given the tasks, only how many each person has open; the card then counts from that and does not claim
  // "No open tasks" for someone who has some.
  const openCount = tasks.length || Number(member.openTasks) || 0
  const listHidden = tasks.length === 0 && openCount > 0
  const room = capacity - openCount
  const late = tasks.filter(isTaskOverdue).length
  const status = room > 0
    ? { text: `Can take ${room} more`, tone: 'text-emerald-700' }
    : room === 0 ? { text: 'Full', tone: 'text-slate-600' } : { text: `${-room} over limit`, tone: 'text-amber-700' }
  const shown = expanded ? tasks : tasks.slice(0, SHOWN)

  return (
    <article aria-label={member.name} className="flex flex-col rounded-2xl border border-slate-200 bg-white p-5 shadow-card">
      <header className="flex items-start gap-3">
        <span aria-hidden="true" className="grid size-11 shrink-0 place-items-center rounded-full bg-brand-50 text-sm font-semibold text-brand-800">{member.initials}</span>
        <div className="min-w-0 flex-1">
          <h3 className="truncate text-sm font-semibold text-slate-900">{member.name}</h3>
          <p className="mt-0.5 flex items-center gap-2 text-xs">
            <Availability value={member.availability} />
            {late > 0 && <span className="font-semibold text-rose-700">{late} late</span>}
            <SignInTag member={member} />
          </p>
        </div>
        {canEdit && <button type="button" onClick={() => onEdit(member)} aria-label={`Edit ${member.name}`} className={cn(editButton, '-mr-2 -mt-1')}>Edit</button>}
      </header>

      <div className="mt-5">
        <div className="flex items-baseline justify-between gap-2 text-xs">
          <span className="text-slate-500">Workload <span className="ml-1 font-semibold tabular-nums text-slate-900">{openCount}/{capacity}</span></span>
          <span className={cn('font-semibold', status.tone)}>{status.text}</span>
        </div>
        <WorkloadBar count={openCount} capacity={capacity} />
      </div>

      <ul aria-label={`Open tasks for ${member.name}`} className="mt-4 divide-y divide-slate-100 border-t border-slate-100">
        {tasks.length === 0 && <li className="py-3 text-xs text-slate-500">{listHidden ? `${openCount} open. The admin sees how many, not which tasks.` : 'No open tasks'}</li>}
        {shown.map((task) => {
          const isLate = isTaskOverdue(task)
          return (
            <li key={task.id}>
              <Link to={`/tasks?task=${task.id}`} className="group flex items-center gap-3 py-2.5 text-xs">
                <span className="min-w-0 flex-1">
                  <span className="block truncate font-medium text-slate-800 group-hover:text-slate-950 group-hover:underline">{task.title}</span>
                  <span className="block truncate text-[11px] text-slate-500">{task.site}{task.status === 'blocked' && <span className="font-semibold text-amber-700"> · Blocked</span>}</span>
                </span>
                <span className={cn('shrink-0 whitespace-nowrap tabular-nums', isLate ? 'font-semibold text-rose-700' : 'text-slate-500')}>{dueText(task)}</span>
              </Link>
            </li>
          )
        })}
      </ul>
      {tasks.length > SHOWN && (
        <button type="button" onClick={() => setExpanded((value) => !value)} aria-expanded={expanded} className="self-start rounded-md py-1 text-xs font-semibold text-slate-600 hover:text-slate-950">
          {expanded ? 'Show less' : `${tasks.length - SHOWN} more`}
        </button>
      )}

      {canAssign && member.availability !== 'leave' && (
        <div className="mt-auto pt-4">
          <Link to={`/tasks?new=task&assignee=${encodeURIComponent(member.name)}`} className="inline-flex h-9 w-full items-center justify-center gap-1.5 rounded-lg border border-slate-200 text-xs font-semibold text-slate-700 transition-colors hover:bg-slate-50 hover:text-slate-950">
            <Plus size={14} />Assign task
          </Link>
        </div>
      )}
    </article>
  )
}

/** Someone who does not take field tasks, as one plain row. */
export function StaffRow({ member, canEdit, onEdit }) {
  return (
    <li className={cn('flex items-center gap-3 px-4 py-3', member.availability === 'leave' && 'opacity-60')}>
      <span aria-hidden="true" className="grid size-9 shrink-0 place-items-center rounded-full bg-slate-100 text-[11px] font-bold text-slate-700">{member.initials}</span>
      <div className="min-w-0 flex-1">
        <p className="truncate text-[13px] font-semibold text-slate-900">{member.name}</p>
        <p className="truncate text-xs text-slate-500">{member.role}<span className="hidden sm:inline"> · <a href={`mailto:${member.email}`} className="hover:text-slate-800">{member.email}</a></span></p>
      </div>
      <SignInTag member={member} />
      <Availability value={member.availability} />
      {canEdit && <button type="button" onClick={() => onEdit(member)} aria-label={`Edit ${member.name}`} className={editButton}>Edit</button>}
    </li>
  )
}
