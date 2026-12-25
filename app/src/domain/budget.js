import { isTaskClosed } from './status.js'

/** The money given for a task: the amount set when it was assigned plus any extra the manager approved. */
export const taskBudget = (task) => Number(task.budget ?? task.estimatedCost ?? 0)

/**
 * Portion of existing task budget already claimed by pending expenses (each pending expense's amount
 * minus the extra budget it requested). Prevents a second expense from auto-approving against budget
 * that a pending over-budget request already depends on.
 */
export function pendingReservedBudget(taskId, expenses = []) {
  if (!taskId) return 0
  return expenses
    .filter((expense) => expense.taskId === taskId && expense.approvalStatus === 'pending')
    .reduce((sum, expense) => sum + Math.max(0, Number(expense.amount || 0) - Number(expense.topUp?.amount || 0)), 0)
}

/** Remaining unreserved budget available for auto-approving a new coordinator expense on a task. */
export function availableTaskBudget(task, expenses) {
  if (!task) return 0
  if (expenses === undefined && Number.isFinite(task.availableBudget)) return Math.max(0, task.availableBudget)
  const reserved = expenses === undefined ? Number(task.pendingReserved || 0) : pendingReservedBudget(task.id, expenses)
  return Math.max(0, taskBudget(task) - Number(task.actualCost || 0) - reserved)
}

/**
 * Budget top-up applied when the manager approves a pending expense that carries an extra-budget request.
 * At least the requested top-up, and always enough to cover any shortfall if other spending happened first.
 */
export function approvedTopUpAmount(task, expense) {
  if (!expense?.topUp) return 0
  const requested = Number(expense.topUp.amount || 0)
  if (!task) return requested
  const shortfall = Math.max(0, Number(task.actualCost || 0) + Number(expense.amount || 0) - taskBudget(task))
  return Math.max(requested, shortfall)
}

/** The extra budget to name on an expense: what was given once it is approved, otherwise what was asked for. */
export const shownTopUp = (expense) => Number((expense.approvalStatus === 'approved' && expense.topUp?.granted) || expense.topUp?.amount || 0)

/** Requests approved before the given amount was kept on the expense: it is read from the task that received it. */
export function withGrantedTopUps(expenses, tasks) {
  const given = new Map(tasks.flatMap((task) => task.budgetTopUps ?? []).filter((item) => item.expenseId).map((item) => [item.expenseId, Number(item.amount)]))
  return expenses.map((expense) => (expense.topUp && !expense.topUp.granted && given.has(expense.id) ? { ...expense, topUp: { ...expense.topUp, granted: given.get(expense.id) } } : expense))
}

export function getDirectSiteExpenses(siteId, tasks, expenses) {
  const taskIds = new Set(tasks.filter((task) => task.siteId === siteId).map((task) => task.id))
  return expenses
    .filter((expense) => expense.approvalStatus === 'approved' && expense.siteId === siteId && (!expense.taskId || !taskIds.has(expense.taskId)))
    .reduce((sum, expense) => sum + Number(expense.amount || 0), 0)
}

export function getSiteActual(siteId, tasks, expenses) {
  const taskActual = tasks
    .filter((task) => task.siteId === siteId)
    .reduce((sum, task) => sum + Number(task.actualCost || 0), 0)
  return taskActual + getDirectSiteExpenses(siteId, tasks, expenses)
}

export function buildSiteBudgetRows(sites, tasks, siteBudgets, expenses) {
  return sites.map((site) => {
    const planned = Number(siteBudgets[site.id] || 0)
    const actual = getSiteActual(site.id, tasks, expenses)
    return {
      id: site.id,
      name: site.name,
      location: site.location,
      planned,
      actual,
      remaining: planned - actual,
      overBudget: actual > planned,
      taskCount: tasks.filter((task) => task.siteId === site.id).length,
    }
  })
}

export function calculateBudgetSummary(siteRows, tasks) {
  const total = siteRows.reduce((sum, row) => sum + row.planned, 0)
  const spent = siteRows.reduce((sum, row) => sum + row.actual, 0)
  const pending = tasks
    .filter((task) => !isTaskClosed(task))
    .reduce((sum, task) => sum + Math.max(taskBudget(task) - Number(task.actualCost || 0), 0), 0)

  return {
    total,
    spent,
    pending,
    remaining: total - spent,
    overBudget: spent > total,
    overBudgetCount: siteRows.filter((row) => row.overBudget).length,
  }
}
