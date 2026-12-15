import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'
import { test } from 'node:test'
import { diagramToText, parseBox, parseDiagram } from '../parseDiagram.js'
import {
  builtInDocs, closedNotice, describeState, fromDateTimeLocal, groupSections, initialsOf, photoUrl, searchSections,
  teamToShow, toDateTimeLocal, windowProblem,
} from '../docsModel.js'
import { buildMarkdown, exportFileName, expandBlocks } from '../exportMarkdown.js'
import { LIVE_KINDS, parseInline, parseMarkdown, plainText, safeHref } from '../parseMarkdown.js'

const defaults = JSON.parse(readFileSync(new URL('../defaultDocs.json', import.meta.url), 'utf8'))
const text = (pieces) => pieces.map((piece) => piece.text ?? text(piece.children ?? [])).join('')

// --- reading Markdown ----------------------------------------------------------------------------------------------------

test('inline marks become pieces and nothing is left as HTML', () => {
  const pieces = parseInline('A **bold** and *soft* word, `code`, and [a link](https://example.org/x).')
  assert.deepEqual(pieces.map((piece) => piece.type), ['text', 'bold', 'text', 'italic', 'text', 'code', 'text', 'link', 'text'])
  assert.equal(pieces[7].href, 'https://example.org/x')
  assert.equal(text(pieces), 'A bold and soft word, code, and a link.')
  assert.deepEqual(parseInline('<script>alert(1)</script>'), [{ type: 'text', text: '<script>alert(1)</script>' }])
})

test('only safe addresses become links', () => {
  for (const ok of ['https://a.org', 'http://a.org', 'mailto:me@a.org', '/report', '#problem']) assert.equal(safeHref(ok), ok)
  for (const bad of ['javascript:alert(1)', ' JavaScript:alert(1)', 'data:text/html,hi', '//evil.example', 'vbscript:x', '']) assert.equal(safeHref(bad), null, bad)
  const [piece] = parseInline('[click](javascript:alert(1))')
  assert.deepEqual(piece, { type: 'text', text: 'click' }) // the label stays, the dangerous address is dropped
})

test('stars inside words and snake_case names are left alone', () => {
  assert.equal(text(parseInline('docs_off and a * b * c')), 'docs_off and a * b * c')
  assert.equal(text(parseInline('2 * 3 and 4*5')), '2 * 3 and 4*5')
})

test('blocks: headings, paragraphs, lists, quotes, rules and code', () => {
  const blocks = parseMarkdown(['# One', '', 'Line a', 'line b', '', '- x', '- y', '  more', '', '1. first', '2) second', '', '> quoted', '> twice', '', '---', '', '```js', 'let a = 1', '```'].join('\n'))
  assert.deepEqual(blocks.map((block) => block.type), ['heading', 'paragraph', 'ul', 'ol', 'quote', 'rule', 'code'])
  assert.equal(blocks[0].level, 3) // the page draws the section title as h2, so a heading in the text starts below it
  assert.equal(text(blocks[1].children), 'Line a line b')
  assert.deepEqual(blocks[2].items.map(text), ['x', 'y more'])
  assert.deepEqual(blocks[3].items.map(text), ['first', 'second'])
  assert.equal(text(blocks[4].children), 'quoted twice')
  assert.deepEqual([blocks[6].lang, blocks[6].text], ['js', 'let a = 1'])
})

test('a table has a header, rows and cells that can hold marks', () => {
  const [table] = parseMarkdown('| Name | Price |\n|---|---|\n| **Pro** | ৳15,000 |\n| Free | 0 \\| none |')
  assert.equal(table.type, 'table')
  assert.deepEqual(table.header.map(text), ['Name', 'Price'])
  assert.equal(table.rows.length, 2)
  assert.equal(table.rows[0][0][0].type, 'bold')
  assert.equal(text(table.rows[1][1]), '0 | none') // an escaped pipe stays in the cell
  assert.deepEqual(parseMarkdown('a | b').map((block) => block.type), ['paragraph']) // a pipe alone is not a table
})

test('the special blocks: live numbers and diagrams, and nothing else is treated as special', () => {
  const blocks = parseMarkdown('```live:stats\n```\n\n```live:nope\n```\n\n```diagram\nA -> B\n```\n\n```diagramish\nx\n```')
  assert.deepEqual(blocks.map((block) => block.type), ['live', 'code', 'diagram', 'code'])
  assert.equal(blocks[0].kind, 'stats')
  assert.deepEqual(LIVE_KINDS, ['stats', 'features', 'models', 'api', 'team'])
  assert.equal(blocks[2].rows[0].boxes.length, 2)
})

test('odd input never throws', () => {
  for (const input of [null, undefined, '', '```', '```diagram', '| a |\n|---|', '>', '-', '1.', '***', '[]()', '**', '*', '\r\n\r\n', 'x'.repeat(100000)]) {
    assert.doesNotThrow(() => parseMarkdown(input), String(input).slice(0, 20))
  }
  assert.deepEqual(parseMarkdown('```\nnever closed\nstill code'), [{ type: 'code', lang: '', text: 'never closed\nstill code' }])
})

test('plain text for search drops the marks and the code', () => {
  assert.equal(plainText('## Hi **there** [link](https://a.org)\n```diagram\nA -> B\n```\n| a | b |'), 'Hi there link a b')
})

// --- diagrams ------------------------------------------------------------------------------------------------------------

test('a diagram line is a row of boxes joined by arrows, and a bar is an arrow down', () => {
  assert.deepEqual(parseBox('Report (resident, photo + map pin)'), { label: 'Report', detail: 'resident, photo + map pin' })
  assert.deepEqual(parseBox('Plain'), { label: 'Plain', detail: '' })
  const rows = parseDiagram('A (one) -> B -> C\n|\nD\n|\n')
  assert.deepEqual(rows.map((row) => row.type), ['row', 'down', 'row']) // a trailing arrow with nothing under it is dropped
  assert.deepEqual(rows[0].boxes.map((box) => box.label), ['A', 'B', 'C'])
  assert.equal(diagramToText(rows), '[A: one] --> [B] --> [C]\n    |\n    v\n[D]')
  assert.deepEqual(parseDiagram('\n\n'), [])
})

// --- the shipped text ----------------------------------------------------------------------------------------------------

test('the text that ships with the app reads cleanly: every block parses and every diagram has boxes', () => {
  assert.ok(defaults.sections.length >= 20)
  for (const section of defaults.sections) {
    const blocks = parseMarkdown(section.body)
    assert.ok(blocks.length, section.id)
    for (const block of blocks.filter((b) => b.type === 'diagram')) assert.ok(block.rows.some((row) => row.type === 'row'), `${section.id}: empty diagram`)
    for (const block of blocks.filter((b) => b.type === 'table')) {
      for (const row of block.rows) assert.equal(row.length, block.header.length, `${section.id}: a table row has the wrong number of cells`)
    }
    for (const link of section.body.matchAll(/\]\(([^)]+)\)/g)) assert.ok(safeHref(link[1]), `${section.id}: unsafe link ${link[1]}`)
  }
})

test('every in-page link in the shipped text points at a section that exists', () => {
  const ids = new Set(defaults.sections.map((section) => section.id))
  for (const section of defaults.sections) {
    for (const link of section.body.matchAll(/\]\(#([^)]+)\)/g)) assert.ok(ids.has(link[1]), `${section.id} links to #${link[1]}`)
  }
})

// --- grouping, closing, the copy without a server ----------------------------------------------------------------------

test('sections are grouped pitch first, and an empty group is left out', () => {
  const groups = groupSections(defaults.sections)
  assert.deepEqual(groups.map((group) => group.id), ['pitch', 'technical'])
  assert.deepEqual(groupSections(defaults.sections.filter((s) => s.group === 'technical')).map((g) => g.id), ['technical'])
})

test('a refusal from the server is told apart from a real error', () => {
  const refusal = (code, details) => Object.assign(new Error('The documentation page is closed.'), { status: 403, code, details })
  assert.deepEqual(closedNotice(refusal('docs_ended', { closes_at: '2026-12-14T10:00:00+00:00' })), { state: 'ended', message: 'The documentation page is closed.', opensAt: null, closesAt: '2026-12-14T10:00:00+00:00' })
  assert.equal(closedNotice(refusal('docs_off')).state, 'off')
  assert.equal(closedNotice(refusal('docs_not_yet', { opens_at: 'x' })).opensAt, 'x')
  assert.equal(closedNotice(Object.assign(new Error('no'), { status: 403, code: 'forbidden' })), null) // some other 403
  assert.equal(closedNotice(Object.assign(new Error('boom'), { status: 500, code: 'docs_off' })), null)
  assert.equal(closedNotice(null), null)
})

test('without a server the page uses the shipped text and the counts the app can work out', () => {
  const page = builtInDocs(defaults, { sites: 5, tasks: 15 }, new Date('2026-12-15T06:00:00Z'))
  assert.equal(page.builtIn, true)
  assert.equal(page.settings.state, 'open')
  assert.deepEqual(page.live.stats, { sites: 5, tasks: 15 })
  assert.equal(page.live.api, null) // the endpoint list needs the server, and says so rather than guessing
  assert.deepEqual(page.sections.map((s) => s.id), defaults.sections.map((s) => s.id))
  assert.ok(page.sections.every((s) => !('draft_body' in s)))
  assert.deepEqual(page.team.map((p) => p.name), defaults.team.map((p) => p.name))
})

test('the shipped team has names and roles, no invented contact details, and the server\'s team wins once there is one', () => {
  assert.ok(defaults.team.length >= 3 && defaults.team.every((p) => p.name && p.role && !p.email))
  const real = [{ id: 'abc', name: 'Real Person', role: 'Dev', email: 'r@x.org', photo_version: 5 }]
  assert.equal(teamToShow(real, defaults.team), real)
  assert.deepEqual(teamToShow([], defaults.team).map((p) => p.name), defaults.team.map((p) => p.name))
  assert.equal(teamToShow(undefined, defaults.team).length, defaults.team.length)
})

test('initials and photo addresses', () => {
  assert.equal(initialsOf('Md. Mahbub Ur Rahman'), 'MR')
  assert.equal(initialsOf('Afrin Jahan Era'), 'AE')
  assert.equal(initialsOf('Cher'), 'C')
  assert.equal(initialsOf('  '), '?')
  assert.equal(photoUrl('http://api.test/api/v1/', { id: 'u1', photo_version: 7 }), 'http://api.test/api/v1/public/docs/team/u1/photo?v=7')
  assert.equal(photoUrl('http://api.test/api/v1', { id: 'u1', photo_version: null }), null)
  assert.equal(photoUrl('', { id: 'u1', photo_version: 7 }), null)
  assert.equal(photoUrl('http://api.test', { id: 'u1', photo: '/team/a.jpg', photo_version: null }), '/team/a.jpg')
})

// --- search ---------------------------------------------------------------------------------------------------------------

test('search finds sections by every word, in the title or the text, and shows where', () => {
  const all = defaults.sections
  assert.equal(searchSections(all, '').length, all.length)
  assert.equal(searchSections(all, '   ').length, all.length)
  const hits = searchSections(all, 'sentinel-2 satellite')
  assert.ok(hits.length >= 2 && hits.every((hit) => hit.snippet.toLowerCase().includes('sentinel-2')))
  assert.deepEqual(searchSections(all, 'zzzzqqqq'), [])
  assert.deepEqual(searchSections(all, 'SECURITY').map((hit) => hit.section.id).includes('security'), true) // the case does not matter
  assert.deepEqual(searchSections(all, 'rf-detr 182').map((h) => h.section.id).slice(0, 1), ['why-now']) // both words, in page order
  const ordered = searchSections(all, 'lake').map((hit) => all.indexOf(hit.section))
  assert.deepEqual(ordered, [...ordered].sort((a, b) => a - b))
})

// --- the schedule ---------------------------------------------------------------------------------------------------------

test('a schedule survives the round trip between the form and the server', () => {
  const iso = '2026-12-20T03:30:00.000Z'
  const local = toDateTimeLocal(iso)
  assert.match(local, /^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}$/)
  assert.equal(fromDateTimeLocal(local), iso) // the same moment, whatever zone this machine is in
  assert.equal(toDateTimeLocal(null), '')
  assert.equal(toDateTimeLocal('garbage'), '')
  assert.equal(fromDateTimeLocal(''), null)
  assert.equal(fromDateTimeLocal('not a date'), null)
  assert.ok(fromDateTimeLocal('2026-12-20T09:00').endsWith('Z')) // always sent with its zone
})

test('a schedule that makes no sense is explained before it is sent', () => {
  assert.equal(windowProblem('', ''), '')
  assert.equal(windowProblem('2026-12-20T09:00', ''), '')
  assert.equal(windowProblem('', '2026-12-20T09:00'), '')
  assert.equal(windowProblem('2026-12-20T09:00', '2026-12-21T09:00'), '')
  assert.equal(windowProblem('2026-12-21T09:00', '2026-12-20T09:00'), 'The page must close after it opens.')
  assert.equal(windowProblem('2026-12-20T09:00', '2026-12-20T09:00'), 'The page must close after it opens.')
  assert.equal(windowProblem('not a date', ''), 'Enter a complete date and time.')
})

test('the editor says in a sentence what a visitor gets now', () => {
  assert.match(describeState({ state: 'off' }), /Switched off/)
  assert.match(describeState({ state: 'not_yet', visible_from: '2026-12-20T03:00:00Z' }), /opens 20 Dec 2026, 9:00 am \(Dhaka time\)/)
  assert.match(describeState({ state: 'ended', visible_until: '2026-12-14T18:00:00Z' }), /ended 15 Dec 2026, 12:00 am \(Dhaka time\)/)
  assert.equal(describeState({ state: 'open', visible_from: null, visible_until: null }), 'Open to everyone now.')
  assert.match(describeState({ state: 'open', visible_until: '2026-12-26T18:00:00Z' }), /until 27 Dec 2026/)
  assert.equal(describeState(null), '')
})

// --- export ---------------------------------------------------------------------------------------------------------------

const live = {
  stats: { sites: 5, tasks: 15, unknown_key: 9 },
  features: [{ name: 'Database', status: 'live', detail: 'Postgres' }, { name: 'Gemini', status: 'not_set_up', detail: 'no key' }],
  models: [{ name: 'rfdetr_nano', file: 'model.onnx', folder: 'waste-detection', size_mb: 30.5 }],
  api_total: 2, api_public: 1,
  api: [{ tag: 'public', endpoints: [{ method: 'GET', path: '/api/v1/public/docs', summary: 'The page.', access: 'public' }, { method: 'PUT', path: '/api/v1/admin/docs/settings', summary: '', access: 'admin' }] }],
}
const team = [{ name: 'Afrin Jahan Era', role: 'Full-stack', email: 'afrin@example.org' }]

test('the export writes the live blocks and diagrams out as plain Markdown', () => {
  const body = '```live:stats\n```\n\n```live:features\n```\n\n```live:models\n```\n\n```live:api\n```\n\n```live:team\n```\n\n```diagram\nA (x) -> B\n```'
  const out = expandBlocks(body, live, team)
  assert.ok(!out.includes('live:') && !out.includes('```diagram'))
  assert.match(out, /\| Water bodies \| 5 \|/)
  assert.ok(!out.includes('unknown_key') && !out.includes('9'))
  assert.match(out, /\| Gemini \| not set up \| no key \|/)
  assert.match(out, /\| rfdetr_nano \| model\.onnx \| waste-detection \| 30.5 \|/)
  assert.match(out, /2 endpoints, 1 of them public\./)
  assert.match(out, /- `GET \/api\/v1\/public\/docs` \(public\): The page\./)
  assert.match(out, /- `PUT \/api\/v1\/admin\/docs\/settings` \(admin\)\n/)
  assert.match(out, /- \*\*Afrin Jahan Era\*\*, Full-stack, afrin@example\.org/)
  assert.match(out, /```text\n\[A: x\] --> \[B\]\n```/)
})

test('without a server the export says the live numbers need it, rather than printing nothing', () => {
  const out = expandBlocks('```live:api\n```\n\n```live:features\n```', { stats: {}, api: null, features: null }, [])
  assert.equal(out.match(/These live numbers appear when the page is served/g).length, 2)
  assert.match(expandBlocks('```live:team\n```', null, []), /No team members have been added yet/)
})

test('the whole page exports pitch first, then the technical documents', () => {
  const sections = [{ id: 't', title: 'Tech', group: 'technical', body: 'Tech text' }, { id: 'p', title: 'Pitch', group: 'pitch', body: 'Pitch text' }]
  const out = buildMarkdown({ sections, team, live, link: 'https://x.org/docs', now: new Date('2026-12-15T06:00:00Z') })
  assert.ok(out.startsWith('# TerraLink: pitch deck and documentation'))
  assert.ok(out.indexOf('# Pitch deck') < out.indexOf('## Pitch') && out.indexOf('## Pitch') < out.indexOf('# Technical documentation'))
  assert.match(out, /Exported 15 Dec 2026, 12:00 pm \(Dhaka time\) from https:\/\/x\.org\/docs/)
  assert.ok(out.endsWith('\n') && !out.endsWith('\n\n'))
  assert.equal(exportFileName(new Date('2026-12-15T06:00:00Z')), 'terralink-docs-2026-12-15.md')
  const real = buildMarkdown({ sections: defaults.sections, team: [], live: null })
  assert.ok(real.length > 20000 && !real.includes('live:') && !real.includes('```diagram'))
})
