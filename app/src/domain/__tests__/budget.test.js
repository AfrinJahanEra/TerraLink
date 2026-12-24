import assert from 'node:assert/strict'
import { test } from 'node:test'
import { approvedTopUpAmount, availableTaskBudget, pendingReservedBudget } from '../budget.js'

test('pendingReservedBudget reserves the uncovered portion of pending expenses on a task', () => {
  const expenses = [
    // Task budget 500: expense of 1,000 asks for +500 top-up, so it claims the remaining 500 of existing budget.
    { id: 'EXP-1', taskId: 'TL-106', approvalStatus: 'pending', amount: 1000, topUp: { amount: 500, reason: 'Extra truck' } },
    // Expenses on other tasks or already decided are ignored.
    { id: 'EXP-2', taskId: 'TL-999', approvalStatus: 'pending', amount: 300 },
    { id: 'EXP-3', taskId: 'TL-106', approvalStatus: 'rejected', amount: 400 },
    { id: 'EXP-4', taskId: 'TL-106', approvalStatus: 'approved', amount: 200 },
  ]

  assert.equal(pendingReservedBudget('TL-106', expenses), 500)
})

test('a second expense cannot auto-approve against budget already claimed by a pending over-budget request', () => {
  const task = { id: 'TL-106', estimatedCost: 500, budget: 500, actualCost: 0 }
  const expenses = [
    { id: 'EXP-1', taskId: 'TL-106', approvalStatus: 'pending', amount: 1000, topUp: { amount: 500, reason: 'Extra truck' } },
  ]

  assert.equal(availableTaskBudget(task, expenses), 0)
  // A 400 expense while EXP-1 is pending sees 0 available budget, so it must request +400 instead of auto-approving.
  const secondExpenseAmount = 400
  assert.equal(secondExpenseAmount <= availableTaskBudget(task, expenses), false)
})

test('approvedTopUpAmount reconciles any shortfall if earlier spending consumed the task budget', () => {
  // If 400 was already spent on a 500 budget, approving a 1,000 expense with a 500 topUp needs +900 so budget reaches 1,400.
  const task = { id: 'TL-106', budget: 500, actualCost: 400 }
  const expense = { id: 'EXP-1', taskId: 'TL-106', amount: 1000, topUp: { amount: 500, reason: 'Extra truck' } }

  const topUp = approvedTopUpAmount(task, expense)
  assert.equal(topUp, 900)
  assert.equal(task.budget + topUp, task.actualCost + expense.amount)
})

test('approvedTopUpAmount preserves a larger coordinator-requested cushion and returns 0 without a topUp', () => {
  const task = { id: 'TL-106', budget: 500, actualCost: 0 }
  const cushioned = { id: 'EXP-1', taskId: 'TL-106', amount: 1000, topUp: { amount: 700, reason: 'Buffer for disposal' } }
  const plain = { id: 'EXP-2', taskId: 'TL-106', amount: 400 }

  assert.equal(approvedTopUpAmount(task, cushioned), 700)
  assert.equal(approvedTopUpAmount(task, plain), 0)
})
