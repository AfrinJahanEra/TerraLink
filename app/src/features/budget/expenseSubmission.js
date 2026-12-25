/**
 * Pure form-state and submission helpers for ExpenseFormModal so validation, state reset,
 * and the `saving` flag lifecycle can be unit-tested without mounting the full UI.
 */

export function initialExpenseFormState({ openTasks, initialTaskId, today }) {
  const defaultTaskId = openTasks.some((task) => task.id === initialTaskId) ? initialTaskId : (openTasks[0]?.id ?? '')
  return {
    date: today,
    amount: '',
    category: 'transport',
    description: '',
    taskId: defaultTaskId,
    receiptNote: '',
    receipt: [],
    topUpAmount: '',
    topUpReason: '',
  }
}

export function validateExpenseSubmission({
  openTasks,
  taskId,
  date,
  today,
  isManager,
  receipt,
  needsTopUp,
  requested,
  over,
  topUpReason,
  formatBdt,
}) {
  const task = openTasks.find((item) => item.id === taskId)
  if (!task) return { error: 'Choose an open task for this expense.' }
  if (date > today) return { error: 'The expense date cannot be in the future.' }
  if (!isManager && !receipt.length) return { error: 'Add a photo of the receipt.' }
  if (needsTopUp && requested < over) return { error: `Request at least ${formatBdt(over)} of extra budget.` }
  if (needsTopUp && topUpReason.trim().length < 5) return { error: 'Say why the extra budget is needed.' }
  return { task, error: '' }
}

/**
 * Runs an expense submission, guaranteeing `saving` always returns to `false` (on both success
 * and failure) and invoking `onSuccessReset` so a still-mounted form cannot keep stale inputs
 * or a revoked receipt preview.
 */
export async function executeExpenseSubmission({
  saving,
  setSaving,
  setError,
  buildPayload,
  onCreate,
  onSuccessReset,
}) {
  if (saving) return false
  setError('')
  setSaving(true)
  try {
    const payload = await buildPayload()
    await onCreate(payload)
    onSuccessReset?.()
    return true
  } catch (failure) {
    setError(failure instanceof Error ? failure.message : 'The expense could not be saved.')
    return false
  } finally {
    setSaving(false)
  }
}
