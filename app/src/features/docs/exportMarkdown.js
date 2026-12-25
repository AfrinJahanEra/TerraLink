/**
 * The whole page as one Markdown file, for download. The live blocks are written out with the numbers as they were when the
 * page was opened, the diagrams and flows become plain text and the figures and bar charts become tables, so the file reads on its own
 * with no TerraLink around it.
 */
import { architectureToText, parseArchitecture } from './parseArchitecture.js'
import { diagramToText, parseDiagram } from './parseDiagram.js'
import { flowToText, parseFlow } from './parseFlow.js'
import { parseBars, parseFigures, parseGallery } from './parseMarkdown.js'
import SAMPLES from './pipelineSamples.json' with { type: 'json' }
import { GROUPS, STAT_LABELS, changelogByDay, endpointList, featureStatus, serviceChecks, whenText } from './docsModel.js'

const NOT_HERE = '_These live numbers appear when the page is served with the TerraLink server._'
const cell = (value) => String(value ?? '').replace(/\|/g, '\\|').replace(/\n/g, ' ')
const table = (header, rows) => [`| ${header.join(' | ')} |`, `|${header.map(() => '---').join('|')}|`, ...rows.map((row) => `| ${row.map(cell).join(' | ')} |`)].join('\n')

function liveText(kind, live, team) {
  if (kind === 'team') {
    return team.length
      ? team.map((person) => `- **${person.name}**, ${person.role}${person.email ? `, ${person.email}` : ''}`).join('\n')
      : '_No team members have been added yet._'
  }
  if (kind === 'stats') {
    const rows = Object.entries(live?.stats ?? {}).filter(([key]) => STAT_LABELS[key]).map(([key, count]) => [STAT_LABELS[key], count.toLocaleString('en')])
    return rows.length ? table(['Measure', 'Now'], rows) : NOT_HERE
  }
  if (kind === 'features') {
    if (!live?.features) return NOT_HERE
    const rows = table(['Feature', 'Status', 'Detail'], live.features.map((f) => [f.name, featureStatus(f.status).label.toLowerCase(), f.detail]))
    return live.saved_at ? `_Saved from the code ${whenText(live.saved_at)}._\n\n${rows}` : rows
  }
  if (kind === 'models') {
    if (!live?.models) return NOT_HERE
    if (!live.models.length) return '_No ONNX models are installed on this server._'
    if (live.models.some((m) => m.size_mb == null)) return table(['Model', 'What it does', 'Measured', 'Licence'], live.models.map((m) => [`${m.name} (${m.folder}/${m.file})`, m.role, m.metrics, m.licence]))
    return table(['Model', 'File', 'Folder', 'Size (MB)'], live.models.map((m) => [m.name, m.file, m.folder, m.size_mb]))
  }
  if (kind === 'activity') {
    const activity = live?.activity
    if (!activity?.series?.length) return '_There was no weekly activity to show._'
    const rows = activity.weeks.map((week, i) => [`Week of ${week}`, ...activity.series.map((series) => series.counts[i])])
    const source = live.saved_at ? 'from the demo workspace in the browser that exported this file' : 'from the database'
    return `_A week at a time, ${source}._\n\n${table(['Week', ...activity.series.map((series) => series.label)], rows)}`
  }
  if (kind === 'status') {
    const rows = serviceChecks({ apiUrl: live?.saved_at ? null : 'server' }).map((check) => [check.name, check.detail])
    return `_Checked from the reader's browser each time the page opens; a file cannot hold the result. What is checked:_\n\n${table(['Service', 'What it is'], rows)}`
  }
  if (kind === 'api') {
    const list = endpointList(live)
    const lines = [`${list.total} endpoints, ${list.open} of them public.${list.saved ? " Listed from the server's code." : ''}`]
    for (const group of list.groups) {
      lines.push('', `**${group.tag}**`, '')
      for (const e of group.endpoints) lines.push(`- \`${e.method} ${e.path}\` (${e.access})${e.summary ? `: ${e.summary}` : ''}`)
    }
    return lines.join('\n')
  }
  return ''
}

function pipelineText(kind) {
  if (kind === 'waste') {
    const rows = SAMPLES.samples.map((s) => [s.title, s.result.hasWaste ? `${s.result.detections.length} areas, ${s.result.coverage}% of the photo, severity ${s.result.severity}` : 'no waste', `${s.ms} ms`])
    return `_The photo check, run with the real detector (version ${SAMPLES.model_version}, threshold ${SAMPLES.threshold}) on sample photos from Wikimedia Commons (CC BY-SA):_\n\n${table(['Photo', 'What it found', 'Time'], rows)}`
  }
  if (kind === 'satellite') return "_The satellite segmenter's saved monthly results on Hatirjheel and Gulshan–Baridhara Lake: open the page to explore them month by month._"
  return ''
}

/** Writes the special blocks of one section's text out as plain Markdown. */
export function expandBlocks(body, live, team) {
  return String(body ?? '')
    .replace(/```live:(\w+)[ \t]*\n```/g, (_, kind) => liveText(kind, live, team))
    .replace(/```pipeline:(\w+)[ \t]*\n```/g, (_, kind) => pipelineText(kind))
    .replace(/```changelog[ \t]*\n```/g, () => table(['Date', 'Pull request'], changelogByDay().flatMap((day) => day.entries.map((e) => [day.date, `[#${e.number}](${e.url}) ${e.title}`]))))
    .replace(/```diagram[ \t]*\n([\s\S]*?)```/g, (_, text) => `\`\`\`text\n${diagramToText(parseDiagram(text))}\n\`\`\``)
    .replace(/```flow[ \t]*\n([\s\S]*?)```/g, (_, text) => flowToText(parseFlow(text)))
    .replace(/```figures[ \t]*\n([\s\S]*?)```/g, (_, text) => table(['Figure', 'What it is'], parseFigures(text).map((f) => [`**${f.value}**`, f.label])))
    .replace(/```architecture[ \t]*\n([\s\S]*?)```/g, (_, text) => architectureToText(parseArchitecture(text)))
    .replace(/```gallery[ \t]*\n([\s\S]*?)```/g, (_, text) => parseGallery(text).map((item) => `- **${item.caption}** (\`${item.src}\`)`).join('\n'))
    .replace(/```bars[ \t]*\n([\s\S]*?)```/g, (_, text) => {
      const { caption, bars } = parseBars(text)
      const rows = table(['', 'Value'], bars.map((bar) => [bar.label, bar.text]))
      return caption ? `**${caption}**\n\n${rows}` : rows
    })
    .trim()
}

export function buildMarkdown({ sections, team = [], live = null, link = '', now = new Date() }) {
  const out = ['# TerraLink: pitch deck and documentation', '']
  out.push(`Exported ${whenText(now.toISOString())}${link ? ` from ${link}` : ''}. The live numbers are as they were at that moment.`, '')
  for (const group of GROUPS) {
    const inGroup = sections.filter((section) => section.group === group.id)
    if (!inGroup.length) continue
    out.push(`# ${group.label}`, '')
    for (const section of inGroup) out.push(`## ${section.title}`, '', expandBlocks(section.body, live, team), '')
  }
  return `${out.join('\n').trim()}\n`
}

export function exportFileName(now = new Date()) {
  return `terralink-docs-${now.toISOString().slice(0, 10)}.md`
}
