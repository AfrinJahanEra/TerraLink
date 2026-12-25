import { useMemo, useState } from 'react'
import { priorityForReport, REPORT_CATEGORIES } from '@/domain/reports'
import { TASK_PRIORITIES } from '@/domain/expenses'
import { useApp } from '@/store/useApp'
import { cn } from '@/shared/utils/cn'
import { addDays, todayInDhaka } from '@/shared/utils/dates'
import { assignableMembers, createActivity, formatTaskDate } from '@/domain/tasks'
import { Button } from '@/shared/components/Button'
import { apiMode } from '@/shared/services/api'

const REQUIRED = 'This field is required.'
const field = (error) => cn(
  'mt-1 block h-10 w-full rounded-lg border bg-white px-3 text-sm text-slate-800 outline-none transition focus:ring-2',
  error ? 'border-rose-400 focus:border-rose-500 focus:ring-rose-100' : 'border-slate-200 focus:border-brand-400 focus:ring-brand-100',
)
const formatDay = (iso) => new Intl.DateTimeFormat('en-GB', { day: '2-digit', month: 'short', year: 'numeric' }).format(new Date(iso))

function Label({ text, required = false, error, className, children }) {
  return (
    <label className={cn('block', className)}>
      <span className="text-xs font-semibold text-slate-700">{text}{required && <span aria-hidden="true" className="ml-0.5 text-rose-600">*</span>}</span>
      {children}
      {error && <span role="alert" className="mt-1 block text-[11px] font-medium text-rose-600">{error}</span>}
    </label>
  )
}

/**
 * The review of one report: verify it and assign the field task in one step, or reject it with a reason.
 * A verified report can be given another task, and a rejected one can be reopened.
 */
export function ReportReview({ report, site, onDone }) {
  const { role, can, tasks, teamMembers, reviewReport, createTask } = useApp()
  const members = useMemo(() => assignableMembers(teamMembers), [teamMembers])
  const category = REPORT_CATEGORIES[report.category]
  const [note, setNote] = useState('')
  const [title, setTitle] = useState(`Respond to ${category.label.toLowerCase()} (${report.id})`)
  const [assignee, setAssignee] = useState(members[0]?.name ?? '')
  const [dueDate, setDueDate] = useState(addDays(todayInDhaka(), 7))
  const [budget, setBudget] = useState('')
  const [priority, setPriority] = useState(() => priorityForReport(report))
  const [addingTask, setAddingTask] = useState(false)
  const [errors, setErrors] = useState({})

  const open = report.status === 'pending' || report.status === 'under_review'
  const canAssign = Boolean(site) && can('tasks.create') && members.length > 0 && report.status !== 'rejected'
  // The server will not verify a report that has no photo until someone has checked the place: send them first (the report
  // goes under review with the field task), then verify once that task is done. The local demo has no such rule.
  const noPhoto = apiMode && !report.photos?.length
  const sendToCheck = noPhoto && report.status === 'pending' && canAssign
  const waitingForCheck = noPhoto && report.status === 'under_review'
  const showTask = canAssign && ((open && !waitingForCheck) || addingTask)
  const last = report.history.at(-1)

  function checkTask() {
    const found = {}
    if (!title.trim()) found.title = REQUIRED
    if (!assignee) found.assignee = REQUIRED
    if (!dueDate) found.dueDate = REQUIRED
    else if (dueDate < todayInDhaka()) found.dueDate = 'The deadline cannot be in the past.'
    if (budget === '') found.budget = REQUIRED
    else if (Number(budget) < 0) found.budget = 'The budget cannot be negative.'
    return found
  }

  /** The task to create alongside the review. Not created here: the review does it in one step, so a failure changes nothing. */
  function taskDraft() {
    const member = members.find((item) => item.name === assignee)
    const id = `TL-${tasks.reduce((highest, item) => Math.max(highest, Number(item.id.replace('TL-', '')) || 0), 100) + 1}`
    return {
      id,
      title: title.trim(),
      description: `Report ${report.id}: ${report.description}\n\nVisit the site, photograph the problem and the work done, and record the cost.`,
      site: site.name,
      siteId: site.id,
      assignee,
      assigneeId: member.id,
      initials: member.initials,
      dueDate,
      due: formatTaskDate(dueDate),
      estimatedCost: Number(budget),
      priority,
      notifications: { email: true, calendar: true },
      reportId: report.id,
      status: 'open',
      assignedBy: role.user.name,
      createdAt: new Date().toISOString(),
      comments: [],
      activityHistory: [createActivity(`Task created from verified report ${report.id}`, role.user.name)],
    }
  }

  async function verify() {
    const found = showTask ? checkTask() : {}
    setErrors(found)
    if (Object.keys(found).length) return
    try {
      const draft = showTask ? taskDraft() : null
      // A report that is still open is verified and given its task in one step; a verified one only gets another task.
      const task = open ? await reviewReport(report.id, sendToCheck ? 'under_review' : 'verified', note.trim() || (sendToCheck ? 'Sent for a field check' : 'Evidence accepted'), draft) : draft ? await createTask(draft) : null
      setNote('')
      setBudget('')
      setAddingTask(false)
      onDone(sendToCheck ? `${task.id} assigned to ${assignee} to check ${report.id}. Verify the report once it is done.` : task ? `${report.id} verified. ${task.id} assigned to ${assignee}.` : `${report.id} verified.`, task)
    } catch (error) {
      setErrors({ form: error instanceof Error ? error.message : 'Something went wrong. Try again.' })
    }
  }

  async function reject() {
    if (note.trim().length < 5) {
      setErrors({ note: 'Write a short reason to reject the report.' })
      return
    }
    try {
      await reviewReport(report.id, 'rejected', note.trim())
    } catch (error) {
      setErrors({ form: error instanceof Error ? error.message : 'Something went wrong. Try again.' })
      return
    }
    setNote('')
    setErrors({})
    onDone(`${report.id} rejected.`)
  }

  return (
    <section aria-label="Review" className="space-y-3">
      <h3 className="text-sm font-semibold text-slate-950">Review</h3>

      {report.status === 'rejected' && <p className="text-xs text-slate-600">Rejected by {last.by}, {formatDay(last.at)}{last.note ? `: ${last.note}` : ''}</p>}
      {report.status === 'verified' && <p className="text-xs text-slate-600">Verified by {last.by}, {formatDay(last.at)}.</p>}

      {open && (
        <Label text="Note" error={errors.note}>
          <textarea value={note} onChange={(event) => { setNote(event.target.value); setErrors((current) => ({ ...current, note: '' })) }} rows={2} placeholder="Optional. Needed to reject." className={cn(field(errors.note), 'h-auto resize-none py-2 text-[13px] leading-5')} />
        </Label>
      )}

      {showTask && (
        <fieldset className="grid gap-3 sm:grid-cols-2">
          <legend className="mb-2 text-xs font-semibold text-slate-500">Field task</legend>
          <Label text="Task" required error={errors.title} className="sm:col-span-2">
            <input value={title} onChange={(event) => setTitle(event.target.value)} className={field(errors.title)} />
          </Label>
          <Label text="Assign to" required error={errors.assignee}>
            <select value={assignee} onChange={(event) => setAssignee(event.target.value)} className={field(errors.assignee)}>
              {members.map((member) => <option key={member.name} value={member.name}>{member.name}</option>)}
            </select>
          </Label>
          <Label text="Priority">
            <select value={priority} onChange={(event) => setPriority(event.target.value)} className={field()}>
              {TASK_PRIORITIES.map((item) => <option key={item} value={item}>{item}</option>)}
            </select>
          </Label>
          <Label text="Deadline" required error={errors.dueDate}>
            <input type="date" min={todayInDhaka()} value={dueDate} onChange={(event) => setDueDate(event.target.value)} className={field(errors.dueDate)} />
          </Label>
          <Label text="Budget (BDT)" required error={errors.budget}>
            <input type="number" min="0" step="any" inputMode="numeric" value={budget} onChange={(event) => setBudget(event.target.value)} placeholder="e.g. 3000" className={field(errors.budget)} />
          </Label>
        </fieldset>
      )}

      {errors.form && <p role="alert" className="text-xs font-medium text-rose-600">{errors.form}</p>}

      <div className="flex flex-wrap justify-end gap-2 pt-1">
        {report.status === 'rejected' && <Button type="button" variant="secondary" onClick={async () => { try { await reviewReport(report.id, 'under_review', 'Review reopened') } catch (error) { setErrors({ form: error.message }) } }} className="h-10 px-5">Reopen review</Button>}
        {open && <Button type="button" variant="secondary" onClick={reject} className="h-10 px-5">Reject</Button>}
        {open && <Button type="button" onClick={verify} className="h-10 px-5">{sendToCheck ? 'Send someone to check' : canAssign && !waitingForCheck ? 'Verify and assign task' : 'Verify report'}</Button>}
        {report.status === 'verified' && canAssign && !addingTask && <Button type="button" variant="secondary" onClick={() => setAddingTask(true)} className="h-10 px-5">{report.tasks?.length ? 'Assign another task' : 'Assign a task'}</Button>}
        {report.status === 'verified' && addingTask && (
          <>
            <Button type="button" variant="secondary" onClick={() => { setAddingTask(false); setErrors({}) }} className="h-10 px-5">Cancel</Button>
            <Button type="button" onClick={verify} className="h-10 px-5">Assign task</Button>
          </>
        )}
      </div>
    </section>
  )
}
