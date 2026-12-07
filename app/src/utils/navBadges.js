import { isTaskClosed } from '../constants/status'
import { isTaskOverdue } from './tasks'

/**
 * How many things wait for the signed-in person behind each sidebar item, keyed by the item's `badge`.
 * The sidebar shows a number only when it is above zero.
 */
export function navBadges(roleId, scope) {
  const open = scope.tasks.filter((task) => !isTaskClosed(task))

  if (roleId === 'coordinator') {
    return {
      // Late, due today, or sent back by the manager.
      tasks: open.filter((task) => isTaskOverdue(task) || task.due === 'Today' || (task.status === 'in_progress' && task.lastReturn)).length,
    }
  }

  return {
    reports: scope.communityReports.filter((report) => report.status === 'pending' || report.status === 'under_review').length,
    siteReviews: scope.sites.filter((site) => site.status === 'needs_review').length,
    tasks: open.filter((task) => task.status === 'awaiting_verification' || isTaskOverdue(task)).length,
    costs: scope.expenses.filter((expense) => expense.approvalStatus === 'pending').length,
  }
}
