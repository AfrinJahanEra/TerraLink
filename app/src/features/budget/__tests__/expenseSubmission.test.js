import assert from 'node:assert/strict'
import { test } from 'node:test'
import { executeExpenseSubmission, initialExpenseFormState, validateExpenseSubmission } from '../expenseSubmission.js'

const formatBdt = (n) => `৳${Number(n).toLocaleString('en-US')}`
const sampleTasks = [
  { id: 'TL-101', siteId: 'dhanmondi-lake', title: 'Clear shoreline waste', status: 'in_progress' },
]

test('initialExpenseFormState starts empty with no stale inputs or receipt preview', () => {
  const state = initialExpenseFormState({ openTasks: sampleTasks, initialTaskId: 'TL-101', today: '2026-12-24' })
  assert.deepEqual(state, {
    date: '2026-12-24',
    amount: '',
    category: 'transport',
    description: '',
    taskId: 'TL-101',
    receiptNote: '',
    receipt: [],
    topUpAmount: '',
    topUpReason: '',
  })
})

test('validateExpenseSubmission checks receipt, date, and over-budget top-up rules', () => {
  const base = {
    openTasks: sampleTasks,
    taskId: 'TL-101',
    date: '2026-12-24',
    today: '2026-12-24',
    isManager: false,
    receipt: [{ file: { name: 'r.jpg' }, url: 'blob:1' }],
    needsTopUp: false,
    requested: 0,
    over: 0,
    topUpReason: '',
    formatBdt,
  }

  assert.equal(validateExpenseSubmission(base).error, '')
  assert.match(validateExpenseSubmission({ ...base, receipt: [] }).error, /photo of the receipt/i)
  assert.equal(validateExpenseSubmission({ ...base, isManager: true, receipt: [] }).error, '')
  assert.match(validateExpenseSubmission({ ...base, date: '2026-12-25' }).error, /in the future/i)
  assert.match(validateExpenseSubmission({ ...base, needsTopUp: true, over: 500, requested: 200, topUpReason: 'Extra truck' }).error, /at least ৳500/i)
  assert.match(validateExpenseSubmission({ ...base, needsTopUp: true, over: 500, requested: 500, topUpReason: 'hi' }).error, /why the extra budget/i)
})

test('executeExpenseSubmission always resets saving to false and clears state after a successful save', async () => {
  let saving = false
  const savingHistory = []
  let error = 'stale error'
  let resets = 0
  const created = []

  const setSaving = (next) => {
    saving = next
    savingHistory.push(next)
  }
  const setError = (next) => { error = next }

  const ok = await executeExpenseSubmission({
    saving,
    setSaving,
    setError,
    buildPayload: async () => ({ amount: 600, description: 'First truck', receiptPhotos: [{ id: 'receipt-1' }] }),
    onCreate: async (payload) => { created.push(payload) },
    onSuccessReset: () => { resets += 1 },
  })

  assert.equal(ok, true)
  assert.equal(saving, false)
  assert.deepEqual(savingHistory, [true, false])
  assert.equal(error, '')
  assert.equal(resets, 1)
  assert.equal(created.length, 1)

  // A second consecutive submission on the same task must not hang or be blocked by saving=true.
  const secondOk = await executeExpenseSubmission({
    saving,
    setSaving,
    setError,
    buildPayload: async () => ({ amount: 400, description: 'Second haul', receiptPhotos: [{ id: 'receipt-2' }] }),
    onCreate: async (payload) => { created.push(payload) },
    onSuccessReset: () => { resets += 1 },
  })

  assert.equal(secondOk, true)
  assert.equal(saving, false)
  assert.deepEqual(savingHistory, [true, false, true, false])
  assert.equal(resets, 2)
  assert.equal(created.length, 2)
})

test('executeExpenseSubmission resets saving to false and preserves form on failure', async () => {
  let saving = false
  let error = ''
  let resets = 0

  const ok = await executeExpenseSubmission({
    saving,
    setSaving: (next) => { saving = next },
    setError: (next) => { error = next },
    buildPayload: async () => ({ amount: 400 }),
    onCreate: async () => { throw new Error('Storage unavailable') },
    onSuccessReset: () => { resets += 1 },
  })

  assert.equal(ok, false)
  assert.equal(saving, false)
  assert.equal(error, 'Storage unavailable')
  assert.equal(resets, 0)
})

test('executeExpenseSubmission ignores duplicate submit while already saving', async () => {
  let called = 0
  const ok = await executeExpenseSubmission({
    saving: true,
    setSaving: () => { called += 1 },
    setError: () => { called += 1 },
    buildPayload: async () => { called += 1; return {} },
    onCreate: async () => { called += 1 },
    onSuccessReset: () => { called += 1 },
  })

  assert.equal(ok, false)
  assert.equal(called, 0)
})
