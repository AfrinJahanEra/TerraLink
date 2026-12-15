/**
 * The whole page as one Markdown file, for download. The live blocks are written out with the numbers as they were when the
 * page was opened, and the diagrams become plain text, so the file reads on its own with no TerraLink around it.
 */
import { diagramToText, parseDiagram } from './parseDiagram.js'
import { GROUPS, STAT_LABELS, whenText } from './docsModel.js'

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
    return live?.features ? table(['Feature', 'Status', 'Detail'], live.features.map((f) => [f.name, f.status === 'live' ? 'live' : 'not set up', f.detail])) : NOT_HERE
  }
  if (kind === 'models') {
    if (!live?.models) return NOT_HERE
    return live.models.length ? table(['Model', 'File', 'Folder', 'Size (MB)'], live.models.map((m) => [m.name, m.file, m.folder, m.size_mb])) : '_No ONNX models are installed on this server._'
  }
  if (kind === 'api') {
    if (!live?.api) return NOT_HERE
    const lines = [`${live.api_total} endpoints, ${live.api_public} of them public.`]
    for (const group of live.api) {
      lines.push('', `**${group.tag}**`, '')
      for (const e of group.endpoints) lines.push(`- \`${e.method} ${e.path}\` (${e.access})${e.summary ? `: ${e.summary}` : ''}`)
    }
    return lines.join('\n')
  }
  return ''
}

/** Writes the special blocks of one section's text out as plain Markdown. */
export function expandBlocks(body, live, team) {
  return String(body ?? '')
    .replace(/```live:(\w+)[ \t]*\n```/g, (_, kind) => liveText(kind, live, team))
    .replace(/```diagram[ \t]*\n([\s\S]*?)```/g, (_, text) => `\`\`\`text\n${diagramToText(parseDiagram(text))}\n\`\`\``)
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
