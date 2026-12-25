import assert from 'node:assert/strict'
import { test } from 'node:test'
import { comparisonLinkFor, DEFAULT_DATES, resolveComparisonDates } from '../comparisonDates.js'

test('resolveComparisonDates falls back to DEFAULT_DATES when neither URL nor saved measurement exists', () => {
  const params = new URLSearchParams()
  assert.deepEqual(resolveComparisonDates({ id: 'dhanmondi-lake', measured: null }, params), DEFAULT_DATES)
})

test('resolveComparisonDates defaults to the site saved comparison dates when URL params are absent', () => {
  const site = {
    id: 'dhanmondi-lake',
    measured: {
      earlier: { acquiredAt: '2025-12-18T04:42:14Z', windowDays: 30 },
      later: { acquiredAt: '2026-12-21T04:41:59Z', windowDays: 30 },
    },
  }
  assert.deepEqual(resolveComparisonDates(site, new URLSearchParams()), {
    from: '2025-12-18',
    to: '2026-12-21',
    windowDays: 30,
  })
})

test('resolveComparisonDates prefers explicit URL query params over saved measurement dates', () => {
  const site = {
    id: 'dhanmondi-lake',
    measured: {
      earlier: { requestedDate: '2025-12-24', acquiredAt: '2025-12-18T04:42:14Z', windowDays: 15 },
      later: { requestedDate: '2026-12-24', acquiredAt: '2026-12-21T04:41:59Z', windowDays: 15 },
    },
  }
  const params = new URLSearchParams({ from: '2024-02-15', to: '2025-02-15', w: '60' })
  assert.deepEqual(resolveComparisonDates(site, params), {
    from: '2024-02-15',
    to: '2025-02-15',
    windowDays: 60,
  })
})

test('comparisonLinkFor falls back to acquisition dates when requestedDate is omitted', () => {
  const site = {
    id: 'dhanmondi-lake',
    measured: {
      earlier: { acquiredAt: '2025-12-18T04:42:14Z' },
      later: { acquiredAt: '2026-12-21T04:41:59Z' },
    },
  }
  assert.equal(comparisonLinkFor(site), '/compare/dhanmondi-lake?from=2025-12-18&to=2026-12-21&w=15')
  assert.equal(comparisonLinkFor({ id: 'dhanmondi-lake', measured: null }), '/compare/dhanmondi-lake')
})
