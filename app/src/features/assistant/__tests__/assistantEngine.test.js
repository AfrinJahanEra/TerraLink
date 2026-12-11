import assert from 'node:assert/strict'
import { registerHooks } from 'node:module'
import { test } from 'node:test'

// The engine is written for Vite: '@/' paths, imports without an extension, and photos imported as files.
const src = new URL('../../../', import.meta.url)
registerHooks({
  resolve(specifier, context, next) {
    const target = specifier.startsWith('@/') ? new URL(specifier.slice(2), src).href : specifier
    const bare = (target.startsWith('.') || target.startsWith('file:')) && !/\.[a-z]+$/i.test(target)
    return next(bare ? `${target}.js` : target, context)
  },
  load(url, context, next) {
    if (url.endsWith('.jpg')) return { format: 'module', source: `export default ${JSON.stringify(url)}`, shortCircuit: true }
    return next(url, context)
  },
})
const { answerQuestion } = await import('../engine/assistantEngine.js')

// Everything is passed in, as in the local demo: the engine itself has to narrow it for a coordinator.
const site = (id, name, extra = {}) => ({ id, name, location: 'Dhaka', areaHa: 5, status: 'needs_review', openReports: 1, reviewNote: `secret note on ${name}`, measured: { result: { verdict: 'decrease', deltaM2: -5000, uncertaintyM2: 900 }, later: {} }, ...extra })
const report = (id, siteId, extra = {}) => ({ id, siteId, category: 'waste_dumping', status: 'verified', description: `seen at ${siteId}`, observedAt: '2026-12-01', createdAt: '2026-12-01', photos: [], reporter: { name: 'Private Person' }, ...extra })
const ctx = {
  isManager: false,
  sites: [site('hatirjheel', 'Hatirjheel'), site('ramna-lake', 'Ramna Lake')],
  reports: [report('RPT-001', 'hatirjheel'), report('RPT-002', 'hatirjheel'), report('RPT-003', 'ramna-lake')],
  tasks: [{ id: 'TL-001', title: 'Clear the bank', siteId: 'hatirjheel', site: 'Hatirjheel', reportId: 'RPT-001', status: 'open', dueDate: '2027-01-10', priority: 'High', budget: 100, actualCost: 0, remainingBudget: 100, pendingCost: 0 }],
  decisions: {}, expenses: [], meetings: [], teamMembers: [], budgetRows: [],
}
const ask = (question, context = ctx) => answerQuestion(question, context).answer
const text = (answer) => [answer.title, ...answer.lines, ...answer.bullets].join('\n')

test('a coordinator hears about a lake where they have a task, without measurements or the manager’s note', () => {
  const answer = ask('How is Hatirjheel?')
  assert.match(text(answer), /^Hatirjheel:/)
  assert.doesNotMatch(text(answer), /Satellite|secret note/)
  assert.match(text(answer), /Reports linked to your tasks: 1/)
})

test('a lake, report or measurement outside their work is declined', () => {
  for (const question of ['How is Ramna Lake?', 'Any waste reports at Ramna?', 'Show details of RPT-002', 'Show details of RPT-003', 'Satellite result for Hatirjheel?']) {
    assert.equal(ask(question).access, 'denied', question)
  }
})

test('lists and summaries hold only their lakes and linked reports', () => {
  for (const question of ["Give me today's summary", 'Which reports are awaiting review?', 'What can you do?']) {
    assert.doesNotMatch(text(ask(question)), /Ramna|RPT-002|RPT-003|Private Person/, question)
  }
  assert.match(text(ask('Show reports')), /RPT-001/)
})

test('the manager still sees every lake', () => {
  assert.match(text(ask('How is Ramna Lake?', { ...ctx, isManager: true })), /Satellite/)
})
