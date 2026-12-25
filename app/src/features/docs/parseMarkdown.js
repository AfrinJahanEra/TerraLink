/**
 * A small Markdown reader for the /docs page. It turns text into plain data (blocks and inline pieces) and the page draws
 * that data as React elements, so the text is never put into the page as HTML: there is nothing to inject.
 *
 * What it understands: headings, paragraphs, bullet and numbered lists, tables, quotes, rules, code blocks, **bold**,
 * *italic*, `code` and [links](https://...). Special code blocks: ```flow (a process in lanes and steps, see parseFlow.js),
 * ```diagram (boxes and arrows), ```figures (big numbers,
 * one `value | label` a line), ```bars (a bar chart, one `label | value` a line, `# caption` on top), ```gallery
 * (screenshots, one `image | caption` a line), ```architecture (a map of the system, see parseArchitecture.js), ```pipeline:waste
 * and ```pipeline:satellite (the two AI checks, step by step, on saved real output), ```changelog (every merged pull
 * request, from the saved history) and ```live:stats,
 * ```live:features, ```live:models, ```live:api, ```live:team, ```live:activity (numbers read from the running system) and ```live:status
 * (the services the page relies on, checked from the reader's browser).
 */
import { parseArchitecture } from './parseArchitecture.js'
import { parseDiagram } from './parseDiagram.js'
import { parseFlow } from './parseFlow.js'

export const LIVE_KINDS = ['stats', 'features', 'models', 'api', 'team', 'status', 'activity']
export const PIPELINE_KINDS = ['waste', 'satellite']

const FENCE = /^```\s*([\w:-]*)\s*$/
const HEADING = /^(#{1,6})\s+(.*?)\s*#*\s*$/
const RULE = /^\s*([-*_])(\s*\1){2,}\s*$/
const BULLET = /^\s*[-*+]\s+(.*)$/
const NUMBERED = /^\s*\d+[.)]\s+(.*)$/
const QUOTE = /^\s*>\s?(.*)$/
const TABLE_DIVIDER = /^\s*\|?\s*:?-{3,}:?\s*(\|\s*:?-{3,}:?\s*)*\|?\s*$/

/** Only these addresses become links. `javascript:`, `data:` and the like are left as plain text. */
export function safeHref(url) {
  const value = String(url ?? '').trim()
  // A backslash after the first slash is read as a second slash by browsers ("/\evil.example" is "//evil.example").
  return /^(https?:\/\/|mailto:|#|\/(?![/\\]))/i.test(value) ? value : null
}

/** Is this link inside the app (so the page can use the router) rather than another site? */
export function isInternal(href) {
  return href.startsWith('/') || href.startsWith('#')
}

// No lookbehind (`(?<!...)`): Safari before 16.4 refuses the whole file if one is in it.
const INLINE = /(`[^`\n]+`)|(\*\*[^*\n]+?\*\*)|(\*(?!\s)[^*\n]*[^*\s]\*)|(\[[^\]\n]+\]\([^)\s]+\))/

/** Splits a line of text into pieces: { type: 'text' | 'code' | 'bold' | 'italic' | 'link', ... }. */
export function parseInline(text) {
  const out = []
  let rest = String(text ?? '')
  while (rest) {
    const found = INLINE.exec(rest)
    if (!found) break
    if (found.index > 0) out.push({ type: 'text', text: rest.slice(0, found.index) })
    const [piece] = found
    if (found[1]) out.push({ type: 'code', text: piece.slice(1, -1) })
    else if (found[2]) out.push({ type: 'bold', children: parseInline(piece.slice(2, -2)) })
    else if (found[3]) out.push({ type: 'italic', children: parseInline(piece.slice(1, -1)) })
    else {
      const split = piece.indexOf('](')
      const label = piece.slice(1, split)
      const href = safeHref(piece.slice(split + 2, -1))
      out.push(href ? { type: 'link', href, children: parseInline(label) } : { type: 'text', text: label })
    }
    rest = rest.slice(found.index + piece.length)
  }
  if (rest) out.push({ type: 'text', text: rest })
  return out
}

function splitRow(line) {
  const body = line.trim().replace(/^\|/, '').replace(/\|$/, '')
  const cells = []
  let cell = ''
  for (let k = 0; k < body.length; k += 1) {
    if (body[k] === '\\' && body[k + 1] === '|') { cell += '|'; k += 1 } // \| is a pipe inside a cell
    else if (body[k] === '|') { cells.push(cell.trim()); cell = '' }
    else cell += body[k]
  }
  cells.push(cell.trim())
  return cells
}

/** A ```figures block: one `value | label` a line, e.g. `11,316 km² | of water lost since 1984`. */
export function parseFigures(text) {
  return String(text ?? '').split('\n').map((line) => line.split('|')).filter((parts) => parts.length >= 2)
    .map(([value, ...label]) => ({ value: value.trim(), label: label.join('|').trim() }))
    .filter((figure) => figure.value && figure.label)
}

/**
 * A ```gallery block: one `image | caption` a line. The image is a path on this site (/docs/screens/01-reports.jpg) or an
 * https address; anything else is dropped, like an unsafe link.
 */
export function parseGallery(text) {
  return String(text ?? '').split('\n').map((line) => {
    const split = line.indexOf('|')
    if (split < 0) return null
    const src = line.slice(0, split).trim()
    const caption = line.slice(split + 1).trim()
    const safe = /^(https:\/\/|\/(?![/\\]))/i.test(src) && !/\s/.test(src)
    return safe && caption ? { src, caption } : null
  }).filter(Boolean)
}

const NUMBER = /\d[\d,]*(?:\.\d+)?/

/**
 * A ```bars block: `label | value` a line, where the value is text with a number in it (`892 km²`, `৳6.0M (40%)`). The bar's
 * length comes from that first number; a line starting with # is the chart's caption.
 */
export function parseBars(text) {
  let caption = ''
  const bars = []
  for (const line of String(text ?? '').split('\n')) {
    const row = line.trim()
    if (!row) continue
    if (row.startsWith('#')) { caption = row.replace(/^#+\s*/, ''); continue }
    const split = row.indexOf('|')
    if (split < 0) continue
    const label = row.slice(0, split).trim()
    const value = row.slice(split + 1).trim()
    const number = NUMBER.exec(value)
    if (label && number) bars.push({ label, text: value, value: Number(number[0].replace(/,/g, '')) })
  }
  return { caption, bars }
}

const startsBlock = (line) => FENCE.test(line) || HEADING.test(line) || RULE.test(line) || BULLET.test(line) || NUMBERED.test(line) || QUOTE.test(line)

/** Reads Markdown into a list of blocks. Never throws: odd input becomes paragraphs. */
export function parseMarkdown(source) {
  const lines = String(source ?? '').replace(/\r\n?/g, '\n').split('\n')
  const blocks = []
  let i = 0
  while (i < lines.length) {
    const line = lines[i]
    if (!line.trim()) { i += 1; continue }

    const fence = FENCE.exec(line)
    if (fence) {
      const body = []
      i += 1
      while (i < lines.length && !/^```\s*$/.test(lines[i])) body.push(lines[i++])
      i += 1 // the closing fence (or the end of the text, for an unclosed block)
      const lang = fence[1].toLowerCase()
      const figures = lang === 'figures' ? parseFigures(body.join('\n')) : []
      const chart = lang === 'bars' ? parseBars(body.join('\n')) : null
      const gallery = lang === 'gallery' ? parseGallery(body.join('\n')) : []
      const map = lang === 'architecture' ? parseArchitecture(body.join('\n')) : null
      const flow = lang === 'flow' ? parseFlow(body.join('\n')) : null
      if (flow?.nodes.length) blocks.push({ type: 'flow', flow })
      else if (lang === 'diagram') blocks.push({ type: 'diagram', rows: parseDiagram(body.join('\n')) })
      else if (figures.length) blocks.push({ type: 'figures', items: figures })
      else if (chart?.bars.length) blocks.push({ type: 'bars', ...chart })
      else if (gallery.length) blocks.push({ type: 'gallery', items: gallery })
      else if (map?.layers.length) blocks.push({ type: 'architecture', map })
      else if (lang === 'changelog') blocks.push({ type: 'changelog' })
      else if (lang.startsWith('live:') && LIVE_KINDS.includes(lang.slice(5))) blocks.push({ type: 'live', kind: lang.slice(5) })
      else if (lang.startsWith('pipeline:') && PIPELINE_KINDS.includes(lang.slice(9))) blocks.push({ type: 'pipeline', kind: lang.slice(9) })
      else blocks.push({ type: 'code', lang, text: body.join('\n') })
      continue
    }

    const heading = HEADING.exec(line)
    if (heading) {
      // The page draws each section's title as the h2, so a heading inside the text starts at h3.
      blocks.push({ type: 'heading', level: heading[1].length <= 2 ? 3 : 4, children: parseInline(heading[2]) })
      i += 1
      continue
    }

    if (RULE.test(line)) { blocks.push({ type: 'rule' }); i += 1; continue }

    if (line.includes('|') && i + 1 < lines.length && TABLE_DIVIDER.test(lines[i + 1]) && lines[i + 1].includes('-')) {
      const header = splitRow(line).map(parseInline)
      const rows = []
      i += 2
      while (i < lines.length && lines[i].trim() && lines[i].includes('|')) rows.push(splitRow(lines[i++]).map(parseInline))
      blocks.push({ type: 'table', header, rows })
      continue
    }

    if (QUOTE.test(line)) {
      const quoted = []
      while (i < lines.length && QUOTE.test(lines[i])) quoted.push(QUOTE.exec(lines[i++])[1])
      blocks.push({ type: 'quote', children: parseInline(quoted.join(' ').trim()) })
      continue
    }

    const list = BULLET.test(line) ? { ordered: false, pattern: BULLET } : NUMBERED.test(line) ? { ordered: true, pattern: NUMBERED } : null
    if (list) {
      const items = []
      while (i < lines.length && list.pattern.test(lines[i])) {
        let text = list.pattern.exec(lines[i++])[1]
        // A line indented under an item carries on that item.
        while (i < lines.length && /^\s{2,}\S/.test(lines[i]) && !BULLET.test(lines[i]) && !NUMBERED.test(lines[i])) text += ` ${lines[i++].trim()}`
        items.push(parseInline(text))
      }
      blocks.push({ type: list.ordered ? 'ol' : 'ul', items })
      continue
    }

    const paragraph = [line.trim()]
    i += 1
    while (i < lines.length && lines[i].trim() && !startsBlock(lines[i])) paragraph.push(lines[i++].trim())
    blocks.push({ type: 'paragraph', children: parseInline(paragraph.join(' ')) })
  }
  return blocks
}

/** The words of a piece of Markdown with the marks removed, for search and for the first line of a result. */
export function plainText(source) {
  return String(source ?? '')
    .replace(/```(?:figures|bars)[ \t]*\n([\s\S]*?)```/g, ' $1 ') // the numbers in these are worth finding
    .replace(/```gallery[ \t]*\n([\s\S]*?)```/g, (_, text) => ` ${parseGallery(text).map((item) => item.caption).join(' ')} `) // captions, not paths
    .replace(/```architecture[ \t]*\n([\s\S]*?)```/g, (_, text) => ` ${parseArchitecture(text).layers.flatMap((layer) => layer.nodes.map((node) => `${node.name} ${node.detail}`)).join(' ')} `)
    .replace(/```[\s\S]*?```/g, ' ')
    .replace(/\[([^\]]+)\]\([^)]*\)/g, '$1')
    .replace(/[`*#>|]/g, ' ')
    .replace(/^\s*-{3,}\s*$/gm, ' ')
    .replace(/\s+/g, ' ')
    .trim()
}
