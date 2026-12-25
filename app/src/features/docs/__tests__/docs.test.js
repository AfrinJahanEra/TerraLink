import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'
import { test } from 'node:test'
import { diagramToText, parseBox, parseDiagram } from '../parseDiagram.js'
import { FLOW_SIZE, flowToText, layoutFlow, parseFlow } from '../parseFlow.js'
import {
  activityDates, assetUrl, builtInDocs, changelogByDay, checkState, weeklyActivity, closedNotice, readyUrl, serviceChecks, statusSummary, describeState, endpointList, featureStatus, featureSummary, fromDateTimeLocal, groupSections, initialsOf,
  nextSections, partsSummary, photoUrl, readingMinutes, searchSections, teamToShow, toDateTimeLocal, windowProblem,
} from '../docsModel.js'
import { buildMarkdown, exportFileName, expandBlocks } from '../exportMarkdown.js'
import { architectureToText, connectionsOf, parseArchitecture } from '../parseArchitecture.js'
import { PLACEHOLDER_ORIGIN, apiOrigin, canTry, pathParams, requestExamples, requestShape } from '../apiExamples.js'
import { LIVE_KINDS, parseBars, parseFigures, parseGallery, parseInline, parseMarkdown, plainText, safeHref } from '../parseMarkdown.js'

const defaults = JSON.parse(readFileSync(new URL('../defaultDocs.json', import.meta.url), 'utf8'))
const apiList = JSON.parse(readFileSync(new URL('../apiList.json', import.meta.url), 'utf8'))
const snapshot = JSON.parse(readFileSync(new URL('../docsSnapshot.json', import.meta.url), 'utf8'))
const samples = JSON.parse(readFileSync(new URL('../pipelineSamples.json', import.meta.url), 'utf8'))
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
  assert.equal(safeHref(`/${String.fromCharCode(92)}evil.example`), null) // a browser reads a backslash as a slash: this is //evil.example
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
  assert.deepEqual(LIVE_KINDS, ['stats', 'features', 'models', 'api', 'team', 'status', 'activity'])
  assert.equal(blocks[2].rows[0].boxes.length, 2)
})

test('big numbers: one value and one label a line, and a line without both is skipped', () => {
  assert.deepEqual(parseFigures('2/3 | less water in central Dhaka\n11,316 km² | lost | since 1984\nno pipe here\n | no value\n'), [
    { value: '2/3', label: 'less water in central Dhaka' },
    { value: '11,316 km²', label: 'lost | since 1984' },
  ])
  const [block] = parseMarkdown('```figures\n5 | lakes in the pilot\n```')
  assert.deepEqual(block, { type: 'figures', items: [{ value: '5', label: 'lakes in the pilot' }] })
})

test('a bar chart takes its length from the first number in each value and keeps the value as written', () => {
  const chart = parseBars('# Water lost (km²)\nSunamganj | 1,892 km²\nProduct and AI | ৳6.0M (40%)\nNo number | soon\nno pipe 12')
  assert.equal(chart.caption, 'Water lost (km²)')
  assert.deepEqual(chart.bars, [
    { label: 'Sunamganj', text: '1,892 km²', value: 1892 },
    { label: 'Product and AI', text: '৳6.0M (40%)', value: 6 },
  ])
  assert.equal(parseMarkdown('```bars\nA | 3\n```')[0].type, 'bars')
  // A block with nothing usable in it is shown as the text it is, not as an empty chart.
  assert.deepEqual(parseMarkdown('```bars\njust words\n```\n\n```figures\nnothing\n```').map((b) => b.type), ['code', 'code'])
})

const SAMPLE_FLOW = `columns Report | Review | Decide
lane Resident
  1 report[Report a problem (photo + pin)]
  3 dropped([Not taken forward (reason recorded)])
lane Manager
  2 review[Review evidence]
  3 confirm{Confirmed?}
lane TerraLink (automatic)
  2 sat[[Satellite comparison]]
report --> review
sat --> review
review --> confirm
confirm -.->|No| dropped`

test('a flow is read as lanes, numbered steps, four kinds of box and arrows', () => {
  const flow = parseFlow(SAMPLE_FLOW)
  assert.deepEqual(flow.problems, [])
  assert.deepEqual(flow.columns, ['Report', 'Review', 'Decide'])
  assert.deepEqual(flow.lanes, ['Resident', 'Manager', 'TerraLink (automatic)'])
  assert.deepEqual(flow.nodes.map((n) => [n.id, n.lane, n.col, n.kind]), [
    ['report', 0, 1, 'step'], ['dropped', 0, 3, 'side'], ['review', 1, 2, 'step'], ['confirm', 1, 3, 'decision'], ['sat', 2, 2, 'auto'],
  ])
  assert.deepEqual([flow.nodes[0].label, flow.nodes[0].detail], ['Report a problem', 'photo + pin'])
  assert.deepEqual(flow.edges[3], { from: 'confirm', to: 'dropped', dashed: true, label: 'No' })
  assert.equal(parseMarkdown('```flow\n' + SAMPLE_FLOW + '\n```')[0].type, 'flow')
})

test('a flow says what it could not draw, and draws the rest', () => {
  const flow = parseFlow('lane A\n  1 a[One]\n  1 b[Same cell]\n  2 a[Same id]\n  0 c[No step]\na --> ghost\na --> a\nwhat is this')
  assert.equal(flow.nodes.length, 1)
  assert.equal(flow.problems.length, 6)
  assert.deepEqual(parseMarkdown('```flow\nnothing usable\n```').map((b) => b.type), ['code'])
  for (const input of [null, '', 'lane', '1 x[', 'a --> b', '99 x[y]']) assert.doesNotThrow(() => layoutFlow(parseFlow(input)))
})

test('the arrows of a flow run between the boxes, never through one, in the sample and in every shipped flow', () => {
  const shipped = defaults.sections.flatMap((s) => [...s.body.matchAll(/^```flow\n([\s\S]*?)^```/gm)].map((m) => m[1]))
  assert.equal(shipped.length, 4) // Architecture draws a clickable map (```architecture) instead
  for (const text of [SAMPLE_FLOW, ...shipped]) checkArrows(layoutFlow(parseFlow(text)))
  const layout = layoutFlow(parseFlow(SAMPLE_FLOW))
  const sat = layout.edges.find((e) => e.from === 'sat')
  assert.equal(sat.points.length, 2) // straight up into the box above
  assert.match(flowToText(parseFlow(SAMPLE_FLOW)), /- 3\. Decide: Manager: Confirmed\?, a decision/)
  assert.match(flowToText(parseFlow(SAMPLE_FLOW)), /- Confirmed\? → Not taken forward \(No\)/)
})

function checkArrows(layout) {
  const { boxW, boxH } = FLOW_SIZE
  const inside = (p, n) => p.x > n.x - boxW / 2 + 0.5 && p.x < n.x + boxW / 2 - 0.5 && p.y > n.y - boxH / 2 + 0.5 && p.y < n.y + boxH / 2 - 0.5
  for (const edge of layout.edges) {
    assert.ok(edge.points.length >= 2)
    for (let i = 1; i < edge.points.length; i += 1) {
      const [p, q] = [edge.points[i - 1], edge.points[i]]
      assert.ok(p.x === q.x || p.y === q.y, 'every piece of an arrow is straight across or straight up and down')
      for (let t = 0; t <= 1; t += 0.05) {
        const point = { x: p.x + (q.x - p.x) * t, y: p.y + (q.y - p.y) * t }
        for (const node of layout.nodes) assert.ok(!inside(point, node), `${edge.from} -> ${edge.to} crosses ${node.id}`)
      }
    }
  }
}

test('odd input never throws', () => {
  for (const input of [null, undefined, '', '```', '```diagram', '```figures', '```bars\n#', '```bars\n | 1', '| a |\n|---|', '>', '-', '1.', '***', '[]()', '**', '*', '\r\n\r\n', 'x'.repeat(100000)]) {
    assert.doesNotThrow(() => parseMarkdown(input), String(input).slice(0, 20))
  }
  assert.deepEqual(parseMarkdown('```\nnever closed\nstill code'), [{ type: 'code', lang: '', text: 'never closed\nstill code' }])
})

test('plain text for search drops the marks and the code, but keeps the words of the figures and the bar charts', () => {
  assert.equal(plainText('## Hi **there** [link](https://a.org)\n```diagram\nA -> B\n```\n| a | b |'), 'Hi there link a b')
  assert.equal(plainText('```figures\n892 km² | lost in Sunamganj\n```\n```bars\n# Lost\nSylhet | 753 km²\n```'), '892 km² lost in Sunamganj Lost Sylhet 753 km²')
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
    for (const block of blocks.filter((b) => b.type === 'flow')) assert.deepEqual(block.flow.problems, [], `${section.id}: a flow line was not understood`)
    assert.ok(!blocks.some((b) => b.type === 'code' && b.lang === 'flow'), `${section.id}: a flow did not parse`)
    assert.ok(!blocks.some((b) => b.type === 'code' && ['figures', 'bars'].includes(b.lang)), `${section.id}: a figures or bars block did not parse`)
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
  assert.deepEqual(defaults.team.map((p) => p.name), ['Md. Mahbub Ur Rahman', 'Naybur Rahman Sinha', 'Afrin Jahan Era', 'Redwan Ahmed Nirob'])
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

test('the export writes big numbers and bar charts as tables', () => {
  const out = expandBlocks('```figures\n2/3 | less water\n```\n\n```bars\n# Spend (24 months)\nProduct and AI | ৳6.0M (40%)\n```', null, [])
  assert.ok(!out.includes('```'))
  assert.match(out, /\| Figure \| What it is \|\n\|---\|---\|\n\| \*\*2\/3\*\* \| less water \|/)
  assert.match(out, /\*\*Spend \(24 months\)\*\*\n\n\| {2}\| Value \|\n\|---\|---\|\n\| Product and AI \| ৳6\.0M \(40%\) \|/)
})

test('without a server the export says the live numbers need it, but still lists the endpoints saved from the code', () => {
  const out = expandBlocks('```live:api\n```\n\n```live:features\n```', { stats: {}, api: null, features: null }, [])
  assert.equal(out.match(/These live numbers appear when the page is served/g).length, 1)
  assert.match(out, new RegExp(`^${apiList.api_total} endpoints, ${apiList.api_public} of them public\\. Listed from the server's code\\.`))
  assert.match(out, /- `GET \/api\/v1\/public\/docs` \(public\)/)
  assert.match(expandBlocks('```live:team\n```', null, []), /No team members have been added yet/)
})

test('the endpoint list saved from the server adds up, and the live list wins when the server answers', () => {
  const endpoints = apiList.api.flatMap((group) => group.endpoints)
  assert.equal(endpoints.length, apiList.api_total)
  assert.equal(endpoints.filter((e) => e.access === 'public').length, apiList.api_public)
  assert.ok(endpoints.every((e) => ['GET', 'POST', 'PUT', 'PATCH', 'DELETE'].includes(e.method) && e.path.startsWith('/') && ['public', 'signed in', 'admin'].includes(e.access)))
  assert.deepEqual(apiList.api.map((group) => group.tag), apiList.api.map((group) => group.tag).toSorted())
  assert.equal(endpointList(null).saved, true)
  assert.deepEqual(endpointList(live), { groups: live.api, total: 2, open: 1, saved: false })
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

// --- the saved snapshot (no server) ----------------------------------------------------------------------------------------

test('with no server the page shows the saved snapshot, dated, and says which features work in the demo', () => {
  const page = builtInDocs(defaults, { sites: 5 }, new Date('2026-12-19T06:00:00Z'))
  assert.equal(page.live.saved_at, snapshot.generated_at)
  assert.deepEqual(page.live.features, snapshot.features)
  assert.deepEqual(page.live.models.map((m) => m.name), ['segformer_b0', 'unet_r34', 'rfdetr_nano'])
  assert.equal(page.live.api_total, apiList.api_total) // the saved endpoint list still counts, so the hero can say so
  const summary = featureSummary(page.live)
  assert.equal(summary.total, snapshot.features.length)
  assert.match(summary.text, /^\d+ of \d+ work in this demo$/)
})

test('every saved feature has a known status and a reason, and the server\'s own words still read the same', () => {
  assert.ok(snapshot.features.every((f) => f.name && f.detail && ['demo', 'saved', 'server'].includes(f.status)))
  assert.ok(snapshot.models.every((m) => m.file.endsWith('.onnx') && m.role && m.metrics && m.licence))
  assert.deepEqual([featureStatus('live').on, featureStatus('not_set_up').on, featureStatus('server').on, featureStatus('nope').label], [true, false, false, 'Not set up'])
  assert.equal(featureSummary({ features: [{ status: 'live' }, { status: 'not_set_up' }] }).text, '1 of 2 running')
  assert.equal(featureSummary({ features: [] }), null)
})

test('the export says the saved facts are saved, and lists models by what they do when there are no file sizes', () => {
  const live = builtInDocs(defaults, {}, new Date('2026-12-19T06:00:00Z')).live
  const out = expandBlocks('```live:features\n```\n\n```live:models\n```', live, [])
  assert.match(out, /_Saved from the code /)
  assert.match(out, /\| works in this demo \|/)
  assert.match(out, /\| Model \| What it does \| Measured \| Licence \|/)
})

// --- two ways in, reading time, next ------------------------------------------------------------------------------------

test('reading time counts words at 200 a minute, never less than one, and leaves diagrams and live blocks out', () => {
  assert.equal(readingMinutes('one two three'), 1)
  assert.equal(readingMinutes(Array(1000).fill('word').join(' ')), 5)
  assert.equal(readingMinutes(`${Array(200).fill('word').join(' ')}\n\n\`\`\`live:api\n\`\`\`\n\n\`\`\`flow\n${Array(900).fill('box').join(' ')}\n\`\`\``), 1)
})

test('the two parts are summed from the shipped text, and each section knows the one to read next', () => {
  const parts = partsSummary(defaults.sections)
  assert.deepEqual(parts.map((p) => [p.id, p.count, p.first]), [['pitch', 12, 'problem'], ['technical', 13, 'overview']])
  assert.ok(parts.every((p) => p.minutes >= 3 && p.minutes <= 30))
  const next = nextSections(defaults.sections)
  assert.deepEqual(next.problem, { id: 'solution', title: 'The solution', newPart: null })
  assert.deepEqual(next.vision, { id: 'overview', title: 'Overview', newPart: 'Technical documentation' })
  assert.equal(next.changelog, null)
})

// --- the gallery ---------------------------------------------------------------------------------------------------------

test('a gallery keeps site paths and https images with a caption, and drops anything else', () => {
  const items = parseGallery('/docs/screens/a.jpg | The A screen\nhttps://example.org/b.png | B\njavascript:alert(1) | bad\n//evil.org/x.jpg | bad\n/no caption.jpg |\nno pipe here')
  assert.deepEqual(items, [{ src: '/docs/screens/a.jpg', caption: 'The A screen' }, { src: 'https://example.org/b.png', caption: 'B' }])
  assert.deepEqual(parseMarkdown('```gallery\n/x.jpg | X\n```').map((b) => b.type), ['gallery'])
  assert.equal(parseMarkdown('```gallery\nnothing usable\n```')[0].type, 'code') // an empty gallery shows what was typed
  assert.equal(plainText('```gallery\n/docs/screens/a.jpg | Budget per lake\n```'), 'Budget per lake') // search finds captions, not paths
  assert.equal(expandBlocks('```gallery\n/docs/screens/a.jpg | Budget\n```', null, []), '- **Budget** (`/docs/screens/a.jpg`)')
  assert.equal(assetUrl('/docs/screens/a.jpg', '/app/'), '/app/docs/screens/a.jpg')
  assert.equal(assetUrl('https://x.org/a.png', '/app/'), 'https://x.org/a.png')
})

test('every screenshot the shipped gallery names is in the app\'s public folder, with a thumbnail', () => {
  const demo = defaults.sections.find((s) => s.id === 'product-demo')
  const block = /```gallery\n([\s\S]*?)```/.exec(demo.body)
  const items = parseGallery(block[1])
  assert.equal(items.length, 8)
  for (const item of items) {
    assert.ok(readFileSync(new URL(`../../../../public${item.src}`, import.meta.url)).length > 10000, item.src)
    assert.ok(readFileSync(new URL(`../../../../public${item.src.replace('/docs/screens/', '/docs/screens/thumbs/')}`, import.meta.url)).length > 5000, item.src)
  }
})

// --- service status ------------------------------------------------------------------------------------------------------

test('the health check is at the server root, and with no server the API row says so instead of failing', () => {
  assert.equal(readyUrl('https://api.example.org/api/v1'), 'https://api.example.org/ready')
  assert.equal(readyUrl('http://127.0.0.1:8000/api/v1/'), 'http://127.0.0.1:8000/ready')
  assert.equal(readyUrl(''), null)
  const none = serviceChecks({ apiUrl: '', base: '/' })
  assert.deepEqual(none.map((c) => c.id), ['web', 'atlas', 'sat', 'imagery', 'api'])
  assert.equal(none.find((c) => c.id === 'api').kind, 'off')
  assert.equal(none.find((c) => c.id === 'web').url, '/favicon.svg')
  const withServer = serviceChecks({ apiUrl: 'https://api.example.org/api/v1', base: '/app' })
  assert.equal(withServer.find((c) => c.id === 'api').url, 'https://api.example.org/ready')
  assert.equal(withServer.find((c) => c.id === 'atlas').url, '/app/atlas/country.json')
  assert.ok(withServer.every((c) => c.kind === 'off' || /^(https:\/\/|\/)/.test(c.url)))
})

test('a check is up, slow from 1.5 s, down when it failed, and the header shows the worst, ignoring what is off', () => {
  assert.equal(checkState({ ok: true, ms: 200 }), 'up')
  assert.equal(checkState({ ok: true, ms: 1500 }), 'slow')
  assert.equal(checkState({ ok: false, ms: 90 }), 'down')
  assert.equal(checkState({ off: true }), 'off')
  const r = (name, state) => ({ name, state })
  assert.equal(statusSummary({ a: r('A', 'up'), b: r('B', 'checking') }).state, 'checking')
  assert.deepEqual(statusSummary({ a: r('A', 'up'), b: r('API', 'off') }), { state: 'up', text: 'All connected services up' })
  assert.deepEqual(statusSummary({ a: r('A', 'up'), b: r('B', 'up') }), { state: 'up', text: 'All services up' })
  assert.deepEqual(statusSummary({ a: r('Map imagery', 'slow'), b: r('B', 'up') }), { state: 'slow', text: 'Map imagery is slow' })
  assert.deepEqual(statusSummary({ a: r('A', 'down'), b: r('B', 'down'), c: r('C', 'slow') }), { state: 'down', text: '2 services down' })
})

// --- weekly activity -----------------------------------------------------------------------------------------------------

test('activity is counted Monday to Sunday over the 12 weeks up to the latest record, and nothing outside them', () => {
  const out = weeklyActivity({
    reports: ['2026-10-12T00:00:00Z', '2026-10-18T23:59:00Z', '2026-10-19T08:00:00Z', 'not a date', '2026-07-01T00:00:00Z'],
    tasks_completed: ['2026-10-06T09:00:00Z'],
  })
  assert.equal(out.weeks.length, 12)
  assert.equal(out.weeks.at(-1), '2026-10-19') // the week of the latest record, a Monday
  assert.equal(out.weeks[0], '2026-08-03')
  const reports = out.series.find((s) => s.key === 'reports')
  assert.deepEqual(reports.counts.slice(-3), [0, 2, 1]) // Sunday 18th ends one week; Monday 19th starts the next
  assert.equal(reports.total, 3) // July is outside the window and the bad date is ignored
  assert.equal(out.series.find((s) => s.key === 'tasks_completed').counts[9], 1)
  assert.deepEqual(out.series.map((s) => s.key), ['reports', 'tasks_created', 'tasks_completed', 'expenses'])
  assert.equal(weeklyActivity({ reports: [] }), null)
  assert.equal(weeklyActivity({ reports: ['2026-10-01T00:00:00Z'] }, { weeks: 4, end: '2026-12-31T00:00:00Z' }).series[0].total, 0)
})

test('the demo workspace gives each series its moments: completion from the resolution, costs from when they were added', () => {
  const dates = activityDates({
    reports: [{ createdAt: 'r1' }, {}],
    tasks: [{ createdAt: 't1', status: 'open' }, { createdAt: 't2', status: 'completed', resolution: { at: 'done2' } }, { status: 'completed', completedAt: 'done3' }],
    expenses: [{ createdAt: 'e1' }, { date: 'e2' }],
  })
  assert.deepEqual(dates, { reports: ['r1'], tasks_created: ['t1', 't2'], tasks_completed: ['done2', 'done3'], expenses: ['e1', 'e2'] })
  const page = builtInDocs(defaults, {}, new Date(), undefined, { weeks: ['2026-10-19'], end: 'x', series: [] })
  assert.deepEqual(page.live.activity.weeks, ['2026-10-19'])
  const out = expandBlocks('```live:activity\n```', { saved_at: 'x', activity: weeklyActivity({ reports: ['2026-10-12T00:00:00Z'] }, { weeks: 2 }) }, [])
  assert.match(out, /\| Week \| Reports sent \| Tasks created \| Tasks completed \| Costs recorded \|/)
  assert.match(out, /\| Week of 2026-10-12 \| 1 \| 0 \| 0 \| 0 \|/)
})

// --- the architecture map ------------------------------------------------------------------------------------------------

test('the architecture block reads layers, parts with their extras, and links, and drops what does not fit', () => {
  const map = parseArchitecture([
    'stray | before | any layer', // no layer yet: ignored
    'layer Browser',
    '  web | Web app | Draws pages | #tech-stack | status=web',
    'layer Server',
    '  api | API | The only writer | status=api | endpoints=all | /atlas | https://evil.org',
    '  bad id | X | y',
    'layer Empty',
    'link web -> api | calls it',
    'link web -> ghost | dropped',
    'link api -> api | dropped',
  ].join('\n'))
  assert.deepEqual(map.layers.map((l) => l.name), ['Browser', 'Server'])
  assert.deepEqual(map.layers[0].nodes[0], { id: 'web', name: 'Web app', detail: 'Draws pages', href: '#tech-stack', status: 'web', endpoints: false })
  assert.deepEqual(map.layers[1].nodes.map((n) => [n.id, n.href, n.status, n.endpoints]), [['api', '/atlas', 'api', true]])
  assert.deepEqual(map.links, [{ from: 'web', to: 'api', label: 'calls it' }])
  assert.deepEqual(connectionsOf(map, 'api'), { out: [], in: [{ id: 'web', name: 'Web app', label: 'calls it' }] })
  assert.match(architectureToText(map), /\*\*Server\*\*\n\n- \*\*API\*\*: The only writer[\s\S]*- Web app → API: calls it/)
  assert.equal(parseMarkdown('```architecture\nlayer A\n  a | A | x\n```')[0].type, 'architecture')
  assert.equal(parseMarkdown('```architecture\nnothing\n```')[0].type, 'code')
})

test('the shipped architecture map has every part linked, real sections and known checks', () => {
  const section = defaults.sections.find((s) => s.id === 'architecture')
  const map = parseArchitecture(/```architecture\n([\s\S]*?)```/.exec(section.body)[1])
  const nodes = map.layers.flatMap((l) => l.nodes)
  assert.ok(nodes.length >= 10)
  const ids = new Set(defaults.sections.map((s) => s.id))
  const checks = new Set(serviceChecks({}).map((c) => c.id))
  for (const node of nodes) {
    assert.ok(map.links.some((l) => l.from === node.id || l.to === node.id), `${node.id} is not connected`)
    if (node.href?.startsWith('#')) assert.ok(ids.has(node.href.slice(1)), `${node.id} links to ${node.href}`)
    if (node.status) assert.ok(checks.has(node.status), `${node.id} status=${node.status}`)
  }
  assert.equal(nodes.filter((n) => n.endpoints).length, 1)
  assert.ok(!section.body.includes('```flow')) // the map replaced the static picture of the same parts
})

// --- request examples ----------------------------------------------------------------------------------------------------

const endpoint = (method, path, access = 'signed in') => ({ method, path, access, summary: '' })

test('every endpoint that takes input has its saved shape, and the shapes name real types', () => {
  const all = apiList.api.flatMap((g) => g.endpoints)
  const keys = new Set(all.map((e) => `${e.method} ${e.path}`))
  assert.ok(Object.keys(apiList.requests).length >= 40)
  for (const [key, shape] of Object.entries(apiList.requests)) {
    assert.ok(keys.has(key), `${key} is not an endpoint`)
    for (const field of [...shape.query, ...(shape.body?.fields ?? [])]) assert.ok(['string', 'integer', 'number', 'boolean', 'array', 'object', 'file'].includes(field.type), `${key} ${field.name}`)
  }
  assert.deepEqual(requestShape(endpoint('GET', '/nope')), { query: [], body: null })
})

test('a public JSON request sends its required fields and no token; the address works with or without a server', () => {
  const ex = requestExamples(endpoint('POST', '/api/v1/public/reports', 'public'))
  assert.ok(ex.url.startsWith(`${PLACEHOLDER_ORIGIN}/api/v1/public/reports`))
  assert.ok(!ex.curl.includes('Authorization') && ex.curl.includes("-H 'Content-Type: application/json'"))
  assert.match(ex.curl, /"description":"text"/)
  assert.ok(!ex.curl.includes('reporter_name')) // optional fields stay out of the example
  assert.match(ex.javascript, /method: 'POST'/)
  assert.match(ex.python, /httpx\.post\(\n {4}"https:\/\/YOUR-TERRALINK-SERVER\/api\/v1\/public\/reports",\n {4}json=\{/)
  assert.equal(apiOrigin('https://api.example.org/api/v1/'), 'https://api.example.org')
  assert.equal(requestExamples(endpoint('GET', '/api/v1/public/sites', 'public'), { apiUrl: 'https://api.example.org/api/v1' }).url, 'https://api.example.org/api/v1/public/sites')
})

test('a photo upload sends a form with the file, a staff call sends the token, and a path parameter is a placeholder', () => {
  const upload = requestExamples(endpoint('POST', '/api/v1/public/reports/photos', 'public'))
  assert.match(upload.curl, /-F 'photo=@photo\.jpg'/)
  assert.match(upload.javascript, /form\.append\('photo', fileInput\.files\[0\]\)/)
  assert.match(upload.python, /files=\{"photo": open\("photo\.jpg", "rb"\)\}/)
  const staff = requestExamples(endpoint('GET', '/api/v1/media/{media_id}'))
  assert.ok(staff.url.endsWith('/api/v1/media/MEDIA_ID') && staff.curl.includes('Bearer $TERRALINK_TOKEN'))
  assert.match(staff.python, /headers=\{"Authorization": f"Bearer \{token\}"\}/)
  assert.deepEqual(pathParams('/a/{x}/b/{y_z}'), ['x', 'y_z'])
  const del = requestExamples(endpoint('DELETE', '/api/v1/admin/docs/team/{team_id}', 'admin'))
  assert.ok(!del.javascript.includes('response.json()') && !del.python.includes('response.json()')) // a delete answers with no body
})

test('only a public GET with nothing to fill in can be sent from the page, and only when there is a server', () => {
  assert.equal(canTry(endpoint('GET', '/api/v1/public/sites', 'public'), 'https://x/api/v1'), true)
  assert.equal(canTry(endpoint('GET', '/api/v1/public/sites', 'public'), ''), false)
  assert.equal(canTry(endpoint('GET', '/api/v1/public/reports/{report_id}', 'public'), 'https://x/api/v1'), false)
  assert.equal(canTry(endpoint('GET', '/api/v1/tasks'), 'https://x/api/v1'), false)
  assert.equal(canTry(endpoint('POST', '/api/v1/public/reports', 'public'), 'https://x/api/v1'), false)
})

// --- the AI pipelines ----------------------------------------------------------------------------------------------------

test('the photo walk-through shows what the real detector returned, with its images and credits, on waste and on a clean shore', () => {
  assert.equal(samples.threshold, 0.214)
  assert.match(samples.model_version, /^[0-9a-f]{12}$/)
  assert.ok(samples.samples.some((s) => s.result.hasWaste) && samples.samples.some((s) => !s.result.hasWaste))
  for (const sample of samples.samples) {
    assert.match(sample.credit, /CC BY-SA/)
    for (const file of [sample.image, sample.input]) assert.ok(readFileSync(new URL(`../../../../public${file}`, import.meta.url)).length > 5000, file)
    const r = sample.result
    assert.equal(r.detections.length > 0, r.hasWaste)
    assert.ok(r.detections.every((d) => d.confidence >= samples.threshold && ['x', 'y', 'w', 'h'].every((k) => d.box[k] >= 0 && d.box[k] <= 1)))
    assert.ok(sample.ms > 0 && sample.ms < 5000)
  }
})

test('pipeline blocks are known kinds, and the export says what the detector found', () => {
  assert.deepEqual(parseMarkdown('```pipeline:waste\n```\n\n```pipeline:satellite\n```').map((b) => [b.type, b.kind]), [['pipeline', 'waste'], ['pipeline', 'satellite']])
  assert.equal(parseMarkdown('```pipeline:nope\n```')[0].type, 'code')
  const out = expandBlocks('```pipeline:waste\n```\n\n```pipeline:satellite\n```', null, [])
  assert.match(out, /\| Floating plastic, Buriganga River \| \d+ areas/)
  assert.match(out, /\| Hatirjheel, a clean shore \| no waste \|/)
  assert.match(out, /segmenter's saved monthly results/)
  const ai = defaults.sections.find((s) => s.id === 'ai-layer').body
  assert.ok(ai.includes('```pipeline:waste') && ai.includes('```pipeline:satellite'))
})

// --- the changelog -------------------------------------------------------------------------------------------------------

test('the changelog is every merged pull request, with a GitHub link, grouped by day, newest first', () => {
  const entries = snapshot.changelog
  assert.ok(entries.length >= 30)
  assert.ok(entries.every((e) => Number.isInteger(e.number) && /^\d{4}-\d{2}-\d{2}$/.test(e.date) && e.title && e.url === `https://github.com/AfrinJahanEra/TerraLink/pull/${e.number}`))
  assert.equal(new Set(entries.map((e) => e.number)).size, entries.length)
  assert.ok(entries.every((e) => !/^Merge pull request/.test(e.title) && !/\(#\d+\)$/.test(e.title)))
  const days = changelogByDay([
    { number: 1, date: '2026-10-18', title: 'a' }, { number: 3, date: '2026-12-07', title: 'c' }, { number: 2, date: '2026-12-07', title: 'b' },
  ])
  assert.deepEqual(days.map((d) => [d.date, d.entries.map((e) => e.number)]), [['2026-12-07', [3, 2]], ['2026-10-18', [1]]])
  assert.equal(parseMarkdown('```changelog\n```')[0].type, 'changelog')
  assert.match(expandBlocks('```changelog\n```', null, []), /\| \d{4}-\d{2}-\d{2} \| \[#\d+\]\(https:\/\/github\.com\/AfrinJahanEra\/TerraLink\/pull\/\d+\) /)
})

test('activity sent by a server exports as from the database, and a server that sends none is not called missing', () => {
  const sent = { activity: { weeks: ['2026-12-07', '2026-12-14'], end: '2026-12-15T12:00:00Z', series: [{ key: 'reports', label: 'Reports sent', counts: [0, 4], total: 4 }] } }
  const out = expandBlocks('```live:activity\n```', sent, [])
  assert.match(out, /from the database/)
  assert.match(out, /\| Week of 2026-12-14 \| 4 \|/)
  assert.equal(expandBlocks('```live:activity\n```', { stats: {} }, []), '_There was no weekly activity to show._')
})
