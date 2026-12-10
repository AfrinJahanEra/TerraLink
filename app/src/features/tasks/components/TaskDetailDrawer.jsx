import { Send, X } from 'lucide-react'
import { useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import { can } from '@/domain/access'
import { canAccessPath } from '@/domain/navigation'
import { useApp } from '@/store/useApp'
import { TASK_STATUS, isTaskClosed } from '@/domain/status'
import { useMeeting } from '@/features/meetings/useMeeting'
import { cn } from '@/shared/utils/cn'
import { formatBdt } from '@/shared/utils/currency'
import { directionsUrl } from '@/shared/utils/directions'
import { isAssignedTo, isTaskOverdue, relativeDue } from '@/domain/tasks'
import { CommunicationHistory } from '@/features/notifications/CommunicationHistory'
import { Badge } from '@/shared/components/Badge'
import { CompletionReview } from './CompletionReview'
import { TaskEvidence } from './TaskEvidence'
import { TaskExpenses } from './TaskExpenses'
import { TaskSection } from './TaskSection'
import { TaskStepper } from './TaskStepper'
import { TaskWorkflow } from './TaskWorkflow'
import { taskButton, taskField, taskLabel } from './taskStyles'

const Dot = () => <span aria-hidden="true" className="text-slate-300">·</span>

/** The manager's plan for open work: who does it, by when, and the budget. Save is on once something changed. */
function TaskPlan({ task, members, onUpdate }) {
  // Reassigning offers field coordinators only; a task still held by someone else keeps that name so it can be moved.
  const options = members.some((member) => member.name === task.assignee)
    ? members
    : [{ id: 'current-assignee', name: task.assignee, initials: task.initials }, ...members]
  const [assignee, setAssignee] = useState(task.assignee)
  const [dueDate, setDueDate] = useState(task.dueDate)
  const [budget, setBudget] = useState(String(task.estimatedCost))
  const changed = assignee !== task.assignee || dueDate !== task.dueDate || Number(budget) !== Number(task.estimatedCost)

  function save(event) {
    event.preventDefault()
    const member = options.find((item) => item.name === assignee)
    // The placeholder for a person who is no longer offered has no real id, and an unchanged person needs none.
    const assigneeId = assignee !== task.assignee && member.id !== 'current-assignee' ? member.id : undefined
    onUpdate({ assignee, assigneeId, initials: member.initials, dueDate, estimatedCost: Number(budget) })
  }

  return (
    <TaskSection title="Plan">
      <form onSubmit={save} className="grid gap-3 sm:grid-cols-[minmax(0,1fr)_10rem_8rem]">
        <label className="block"><span className={taskLabel}>Person</span><select value={assignee} onChange={(event) => setAssignee(event.target.value)} className={cn(taskField, 'h-11 sm:h-10')}>{options.map((member) => <option key={member.id} value={member.name}>{member.name}</option>)}</select></label>
        <label className="block"><span className={taskLabel}>Deadline</span><input type="date" required value={dueDate} onChange={(event) => setDueDate(event.target.value)} className={cn(taskField, 'h-11 sm:h-10')} /></label>
        <label className="block"><span className={taskLabel}>Budget (৳){task.extraBudget ? <span className="text-slate-400"> +{formatBdt(task.extraBudget)}</span> : null}</span><input type="number" min="0" required value={budget} onChange={(event) => setBudget(event.target.value)} className={cn(taskField, 'h-11 sm:h-10')} /></label>
        <div className="sm:col-span-3"><button type="submit" disabled={!changed} className={taskButton('secondary')}>Save changes</button></div>
      </form>
    </TaskSection>
  )
}

/** One task, opened from the list: what it is, what can happen next, the photos, the money, the plan and the notes. */
export function TaskDetailDrawer({
  task, report, site, expenses, role, members, logs = [],
  onClose, onUpdate, onAddComment, onSetStatus, onSubmitCompletion, onReviewCompletion, onAddExpense, onReviewExpense,
  onEmailReminder, onAddBudget,
}) {
  const [comment, setComment] = useState('')
  const [sendingEmail, setSendingEmail] = useState(false)
  const { openMeeting, canMeet } = useMeeting()
  const { resendInvitations } = useApp() // only with the TerraLink server
  const permitted = (permission) => can(role.id, permission)
  // The field coordinator sees what the work needs; the manager also gets the plan, the follow-ups and the record.
  const fieldView = role.id === 'coordinator'
  const ownTask = fieldView && isAssignedTo(task, role.user)
  // A coordinator can act only on their own tasks; the manager acts on any task their permissions allow.
  const forThisTask = (permission) => permitted(permission) && (!fieldView || ownTask)
  const closed = isTaskClosed(task)
  const active = ['open', 'in_progress', 'blocked'].includes(task.status)
  const canAssign = permitted('tasks.assign')
  const canComment = forThisTask('tasks.comment')
  const status = TASK_STATUS[task.status]
  const urgent = task.priority === 'High' || task.priority === 'Urgent'
  // Directions to the reported spot when the task came from a report, otherwise to the lake.
  const destination = report ? [report.latitude, report.longitude] : site?.coordinates
  const mapsUrl = destination ? directionsUrl(destination) : ''
  const link = 'font-semibold text-brand-700 hover:text-brand-900'

  useEffect(() => {
    const onKeyDown = (event) => {
      if (event.key === 'Escape') onClose()
    }
    window.addEventListener('keydown', onKeyDown)
    return () => window.removeEventListener('keydown', onKeyDown)
  }, [onClose])

  async function sendEmailReminder() {
    setSendingEmail(true)
    try {
      await onEmailReminder()
    } finally {
      setSendingEmail(false)
    }
  }

  function submitComment(event) {
    event.preventDefault()
    if (!comment.trim()) return
    onAddComment(comment.trim())
    setComment('')
  }

  const followUps = !fieldView && active ? [
    permitted('tasks.remind') && onEmailReminder && <button key="email" type="button" onClick={sendEmailReminder} disabled={sendingEmail} className={taskButton('secondary')}>{sendingEmail ? 'Sending…' : 'Send reminder'}</button>,
    canMeet && <button key="meet" type="button" onClick={() => { const member = members.find((item) => item.name === task.assignee); openMeeting({ task, guests: member?.email ? [{ name: member.name, email: member.email }] : [] }) }} className={taskButton('secondary')}>Set up meeting</button>,
  ].filter(Boolean) : []

  return (
    <div className="fixed inset-0 z-[1000] bg-slate-950/35" role="dialog" aria-modal="true" aria-labelledby="task-drawer-title">
      <button type="button" className="absolute inset-0 cursor-default" onClick={onClose} aria-label="Close task details" />
      <aside className="absolute inset-y-0 right-0 z-10 flex w-full max-w-xl flex-col overflow-hidden bg-white shadow-pop">
        <header className="flex items-start gap-3 border-b border-slate-100 px-5 py-4">
          <div className="min-w-0 flex-1">
            <h2 id="task-drawer-title" className="text-base font-semibold leading-6 text-slate-950">{task.title}</h2>
            <div className="mt-1.5 flex flex-wrap items-center gap-x-1.5 gap-y-1 text-xs text-slate-500">
              <Badge tone={status.tone} className="mr-1">{status.label}</Badge>
              <span className="tabular-nums">{task.id}</span>
              {!fieldView && <><Dot /><span>{task.assignee}</span></>}
              {!closed && <><Dot /><span className={isTaskOverdue(task) ? 'font-medium text-rose-600' : ''}>{relativeDue(task)}</span></>}
              {urgent && !closed && <><Dot /><span className="font-medium text-slate-700">{task.priority} priority</span></>}
            </div>
          </div>
          <button type="button" onClick={onClose} aria-label="Close task details" className="grid size-9 shrink-0 place-items-center rounded-lg text-slate-500 hover:bg-slate-100 hover:text-slate-800"><X size={18} /></button>
        </header>

        <div className="flex-1 overflow-y-auto px-5 pb-10 pt-5">
          {task.description && <p className="whitespace-pre-line text-sm leading-6 text-slate-700">{task.description}</p>}
          <p className="mt-2 flex flex-wrap gap-x-4 gap-y-1 text-xs">
            {!fieldView && canAccessPath(role.id, `/sites/${task.siteId}`) ? <Link to={`/sites/${task.siteId}`} className={link}>{task.site}</Link> : <span className="font-medium text-slate-600">{task.site}</span>}
            {fieldView && mapsUrl && <a href={mapsUrl} target="_blank" rel="noreferrer" className={link}>Directions</a>}
            {!fieldView && task.reportId && permitted('community.view') && <Link to={`/community?report=${task.reportId}`} className={link}>Report {task.reportId}</Link>}
          </p>

          <TaskStepper status={task.status} className="mt-6" />
          <TaskWorkflow task={task} role={role} onSetStatus={onSetStatus} onSubmitCompletion={onSubmitCompletion}>{followUps}</TaskWorkflow>
          <TaskEvidence task={task} report={report} detailed={!fieldView} />
          <CompletionReview task={task} report={report} isManager={permitted('tasks.review')} onReview={onReviewCompletion} />
          <TaskExpenses task={task} expenses={expenses} simple={fieldView} canAdd={!closed && forThisTask('expenses.add')} canReview={permitted('expenses.approve')} onAdd={onAddExpense} onReview={onReviewExpense} canAddBudget={canAssign && !closed} onAddBudget={onAddBudget} />
          {canAssign && active && <TaskPlan task={task} members={members} onUpdate={onUpdate} />}

          {(canComment || task.comments.length > 0) && (
            <TaskSection title="Notes">
              {canComment && (
                <form onSubmit={submitComment} className="flex gap-2">
                  <input value={comment} onChange={(event) => setComment(event.target.value)} placeholder="Add a note" aria-label="Add a note" className={cn(taskField, 'h-11 min-w-0 flex-1 sm:h-10')} />
                  <button type="submit" disabled={!comment.trim()} aria-label="Add note" className="grid size-11 shrink-0 place-items-center rounded-lg bg-brand-700 text-white transition hover:bg-brand-800 disabled:opacity-40 sm:size-10"><Send size={15} /></button>
                </form>
              )}
              {task.comments.length > 0 && (
                <ul className="mt-3 space-y-3">
                  {task.comments.map((item) => (
                    <li key={item.id}>
                      <p className="text-xs leading-5 text-slate-700">{item.text}</p>
                      <p className="mt-0.5 text-[11px] text-slate-400">{item.author} · {item.time}</p>
                    </li>
                  ))}
                </ul>
              )}
            </TaskSection>
          )}

          {!fieldView && (
            <details className="group mt-8 border-t border-slate-100 pt-4">
              <summary className="cursor-pointer list-none text-xs font-semibold text-slate-500 hover:text-slate-900 [&::-webkit-details-marker]:hidden">
                <span className="group-open:hidden">Show history</span><span className="hidden group-open:inline">Hide history</span>
              </summary>
              <ol className="mt-3 space-y-2.5">
                {task.activityHistory.map((item) => (
                  <li key={item.id}>
                    <p className="text-xs text-slate-700">{item.action}</p>
                    <p className="mt-0.5 text-[11px] text-slate-400">{item.actor} · {item.time}</p>
                  </li>
                ))}
              </ol>
              {logs.length > 0 && <div className="mt-3"><CommunicationHistory logs={logs} onResend={resendInvitations && can(role.id, 'schedule.manage') ? (meetingId) => { void resendInvitations(meetingId).catch(() => undefined) } : undefined} /></div>}
            </details>
          )}
        </div>
      </aside>
    </div>
  )
}
