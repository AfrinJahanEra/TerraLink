import assert from 'node:assert/strict'
import { test } from 'node:test'
import { DISAGREEMENT_WARNING, LIMITED_WARNING, recheckComparison } from '../observations.js'

const saved = (earlier, later, verdict = 'decrease') => ({
  id: 'CMP-001', earlier: { agreement: earlier }, later: { agreement: later },
  result: { verdict, reliable: true, deltaM2: -60000, warnings: [LIMITED_WARNING, 'Far apart in the season.'] },
})

test('a saved comparison whose water layers disagree gets the verdict it would get today', () => {
  const { result } = recheckComparison(saved(0.67, 0.2))
  assert.equal(result.verdict, 'not_reliable')
  assert.equal(result.reliable, false)
  assert.deepEqual(result.warnings, [DISAGREEMENT_WARNING, 'Far apart in the season.'])
  assert.equal(result.deltaM2, -60000)
})

test('other comparisons are left exactly as they were saved', () => {
  for (const item of [saved(0.5, 0.9), saved(undefined, null), saved(0.1, 0.1, 'not_reliable'), undefined]) assert.equal(recheckComparison(item), item)
})
