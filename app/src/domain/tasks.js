import { isTaskClosed } from './status'
import { addDays, todayInDhaka } from '@/shared/utils/dates'

/** Team role that does field work. Tasks can only be assigned to people holding it. */
export const FIELD_ROLE = 'Field Coordinator'

export const isFieldCoordinator = (member) => member?.role === FIELD_ROLE

/** The server says who can be given work (a coordinator who can sign in); the local demo only knows the job title. */
export const canBeAssigned = (member) => member?.canBeAssigned ?? isFieldCoordinator(member)

export const assignableMembers = (members) => members.filter(canBeAssigned)

/**
 * Is this task this person's? The id decides when both have one (the server's records); the name is the fallback for the
 * local demo, whose older records were written before tasks carried an assignee id.
 */
export const isAssignedTo = (task, person) => {
  if (!task || !person) return false
  return task.assigneeId && person.id ? task.assigneeId === person.id : task.assignee === person.name
}

export function isTaskOverdue(task) {
  if (!task.dueDate || isTaskClosed(task)) return false
  const today = new Date()
  today.setHours(0, 0, 0, 0)
  return new Date(`${task.dueDate}T00:00:00`) < today
}

/** Whole days from today to the deadline; negative once it has passed. Uses the same local day as `isTaskOverdue`. */
export function daysUntilDue(dueDate) {
  if (!dueDate) return null
  const today = new Date()
  today.setHours(0, 0, 0, 0)
  return Math.round((new Date(`${dueDate}T00:00:00`) - today) / 86400000)
}

/** Deadline phrased relative to today for open work; falls back to the date when it is more than a week away. */
export function relativeDue(task) {
  const days = daysUntilDue(task.dueDate)
  if (days === null) return task.due
  if (days === 0) return 'Due today'
  if (days === 1) return 'Due tomorrow'
  if (days > 1) return days <= 7 ? `Due in ${days} days` : `Due ${task.due}`
  return `${-days} ${days === -1 ? 'day' : 'days'} overdue`
}

/**
 * The report whose photo is the "before" for a task: the report it was opened from, or, for work that came out of a
 * site review and has no report, the newest photographed report on the same lake from before the work was submitted.
 * Rejected reports are never used as evidence.
 */
export function beforeReportFor(task, reports) {
  const linked = task.reportId ? reports.find((report) => report.id === task.reportId) ?? null : null
  if (linked?.photos?.length) return linked
  const cutoff = task.submissions?.at(-1)?.submittedAt
  const onSite = reports
    .filter((report) => report.siteId === task.siteId && report.status !== 'rejected' && report.photos?.length && (!cutoff || report.createdAt <= cutoff))
    .sort((a, b) => b.createdAt.localeCompare(a.createdAt))
  return onSite[0] ?? linked
}

const PRIORITY_RANK = { Urgent: 0, High: 1, Medium: 2, Low: 3 }

/**
 * The order of the task list. Open work goes by deadline, so late tasks come first and higher priority breaks a tie;
 * finished work goes newest first.
 */
export function orderTasks(tasks) {
  const closedAt = (task) => task.resolution?.at ?? task.dueDate ?? ''
  return [...tasks].sort((a, b) => {
    const closedA = isTaskClosed(a)
    if (closedA !== isTaskClosed(b)) return closedA ? 1 : -1
    if (closedA) return closedAt(b).localeCompare(closedAt(a))
    return (a.dueDate ?? '9999').localeCompare(b.dueDate ?? '9999') || (PRIORITY_RANK[a.priority] ?? 9) - (PRIORITY_RANK[b.priority] ?? 9)
  })
}

/** Short deadline label that stays correct as days pass. */
export function dueLabel(dueDate) {
  const today = todayInDhaka()
  if (dueDate === today) return 'Today'
  if (dueDate === addDays(today, 1)) return 'Tomorrow'
  return formatTaskDate(dueDate)
}

export function formatTaskDate(dateValue) {
  return new Intl.DateTimeFormat('en-GB', { day: '2-digit', month: 'short' })
    .format(new Date(`${dateValue}T12:00:00`))
}

export function createActivity(action, actor) {
  return {
    id: `history-${Date.now()}-${Math.random().toString(36).slice(2, 6)}`,
    action,
    actor,
    at: new Date().toISOString(),
    time: new Intl.DateTimeFormat('en-GB', { day: '2-digit', month: 'short', year: 'numeric' }).format(new Date()),
  }
}
