import { shownTopUp } from '@/domain/budget'
import { REPORT_CATEGORIES } from '@/domain/reports'
import { isTaskClosed } from '@/domain/status'
import { formatBdt } from '@/shared/utils/currency'
import { addDays, formatShortDate, todayInDhaka } from '@/shared/utils/dates'
import { daysUntilDue, isTaskOverdue } from '@/domain/tasks'

const late = (task) => `${-daysUntilDue(task.dueDate)}d late`
const dhakaDay = (iso) => new Intl.DateTimeFormat('en-CA', { timeZone: 'Asia/Dhaka' }).format(new Date(iso))
/** How long an answer to a request for extra money stays in the bell. */
export const DECIDED_DAYS = 7

/**
 * What waits for the signed-in person, in groups for the bell in the top bar. Each item links to the thing itself
 * and stays until the work is done; the bell counts only the items not seen yet. Empty groups are left out.
 * `scope` is the role's own view of the workspace, so a coordinator only hears about their own tasks.
 */
export function notificationGroups(roleId, scope) {
  // The admin keeps the team and nothing of the programme (no lakes, reports, tasks or money), so there is nothing to be told about
  // and every link in the manager's groups would lead to a page the admin cannot open.
  if (roleId === 'admin') return []

  const open = scope.tasks.filter((task) => !isTaskClosed(task))
  const lake = (siteId) => scope.sites.find((site) => site.id === siteId)?.name
  const taskLink = (task) => `/tasks?task=${task.id}`

  const groups = roleId === 'coordinator'
    ? [
        {
          id: 'returned', label: 'Sent back to you', to: '/tasks',
          items: open.filter((task) => task.status === 'in_progress' && task.lastReturn).map((task) => ({ id: `returned:${task.id}:${task.lastReturn.at}`, title: task.title, detail: task.lastReturn.note, to: taskLink(task) })),
        },
        {
          // A request for extra budget has no task to finish, so its answer is shown for a week and then leaves the bell.
          id: 'decided', label: 'Money requests decided', to: '/tasks',
          items: scope.expenses
            .filter((expense) => expense.topUp && ['approved', 'rejected'].includes(expense.approvalStatus) && expense.reviewedAt && dhakaDay(expense.reviewedAt) >= addDays(todayInDhaka(), -DECIDED_DAYS))
            .map((expense) => ({
              id: `decided:${expense.id}:${expense.reviewedAt}`,
              title: `${formatBdt(shownTopUp(expense))} extra · ${expense.description}`,
              detail: `${expense.approvalStatus === 'approved' ? 'Approved' : 'Rejected'}${expense.reviewNote ? `: ${expense.reviewNote}` : ''}`,
              to: expense.taskId ? `/tasks?task=${expense.taskId}` : '/tasks',
            })),
        },
        {
          id: 'late', label: 'Late', to: '/tasks',
          items: open.filter(isTaskOverdue).map((task) => ({ id: `late:${task.id}`, title: task.title, detail: `${task.site} · ${late(task)}`, to: taskLink(task) })),
        },
        {
          id: 'today', label: 'Due today', to: '/tasks',
          items: open.filter((task) => daysUntilDue(task.dueDate) === 0).map((task) => ({ id: `today:${task.id}:${task.dueDate}`, title: task.title, detail: task.site, to: taskLink(task) })),
        },
      ]
    : [
        {
          id: 'reports', label: 'Reports to review', to: '/community',
          items: scope.communityReports
            .filter((report) => report.status === 'pending' || report.status === 'under_review')
            .sort((a, b) => b.createdAt.localeCompare(a.createdAt))
            .map((report) => ({ id: `report:${report.id}`, title: REPORT_CATEGORIES[report.category]?.label ?? 'Report', detail: `${lake(report.siteId) ?? 'Other place'} · ${formatShortDate(report.observedAt)}`, to: `/community?report=${report.id}` })),
        },
        {
          id: 'approve', label: 'Work to approve', to: '/tasks',
          items: open.filter((task) => task.status === 'awaiting_verification').map((task) => ({ id: `approve:${task.id}`, title: task.title, detail: `${task.assignee} · ${task.site}`, to: taskLink(task) })),
        },
        {
          id: 'money', label: 'Money requests', to: '/budget',
          items: scope.expenses
            .filter((expense) => expense.approvalStatus === 'pending')
            .map((expense) => ({ id: `money:${expense.id}`, title: `${formatBdt(expense.amount)} · ${expense.description}`, detail: [lake(expense.siteId), expense.createdBy].filter(Boolean).join(' · '), to: '/budget' })),
        },
        {
          id: 'late', label: 'Late tasks', to: '/tasks',
          items: open.filter((task) => isTaskOverdue(task) && task.status !== 'awaiting_verification').map((task) => ({ id: `late:${task.id}`, title: task.title, detail: `${task.assignee} · ${late(task)}`, to: taskLink(task) })),
        },
        {
          id: 'decide', label: 'Lakes to decide', to: '/sites',
          items: scope.sites.filter((site) => site.status === 'needs_review').map((site) => ({ id: `decide:${site.id}`, title: site.name, detail: site.measured ? 'Satellite change to review' : 'New lake: waiting for its first satellite comparison', to: `/sites/${site.id}` })),
        },
      ]

  return groups.filter((group) => group.items.length)
}
