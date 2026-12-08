import { isTaskClosed } from '../constants/status'

/** The money given for a task: the amount set when it was assigned plus any extra the manager approved. */
export const taskBudget = (task) => Number(task.budget ?? task.estimatedCost ?? 0)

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
