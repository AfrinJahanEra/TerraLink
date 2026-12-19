/**
 * The ```architecture block: the system as layers of parts, and the connections between them, drawn as a map the reader
 * can click. Plain data, no React, so the Node tests and the Markdown export use it too.
 *
 *   layer Server
 *     api | API | FastAPI, the only writer. | #api | status=api | endpoints=all
 *   link web -> api | Calls with the sign-in token
 *
 * A part is `id | name | what it does`, then any of: a link to a section (#api) or a page (/atlas), `status=<check>` (one
 * of the service checks: web, atlas, sat, imagery, api) and `endpoints=all` (show the API's endpoint count). A link is
 * `from -> to | what passes`. Links to parts that do not exist are dropped; odd lines are ignored.
 */
const ID = /^[a-z][\w-]*$/i

export function parseArchitecture(text) {
  const layers = []
  const links = []
  for (const raw of String(text ?? '').split('\n')) {
    const line = raw.trim()
    if (!line || line.startsWith('#')) continue
    const layer = /^layer\s+(.+)$/i.exec(line)
    if (layer) { layers.push({ name: layer[1].trim(), nodes: [] }); continue }
    const link = /^link\s+([\w-]+)\s*->\s*([\w-]+)\s*(?:\|\s*(.*))?$/i.exec(line)
    if (link) { links.push({ from: link[1], to: link[2], label: (link[3] ?? '').trim() }); continue }
    const parts = line.split('|').map((part) => part.trim())
    if (parts.length < 3 || !ID.test(parts[0]) || !parts[1] || !layers.length) continue
    const node = { id: parts[0], name: parts[1], detail: parts[2], href: null, status: null, endpoints: false }
    for (const extra of parts.slice(3)) {
      if (extra.startsWith('status=')) node.status = extra.slice(7).trim() || null
      else if (extra === 'endpoints=all') node.endpoints = true
      else if (!node.href && /^(#[\w-]+|\/(?!\/)\S*)$/.test(extra)) node.href = extra // a section or a page here, never another site
    }
    layers.at(-1).nodes.push(node)
  }
  const kept = layers.filter((layer) => layer.nodes.length)
  const ids = new Set(kept.flatMap((layer) => layer.nodes.map((node) => node.id)))
  return { layers: kept, links: links.filter((link) => ids.has(link.from) && ids.has(link.to) && link.from !== link.to) }
}

/** For one part: what it sends to and what it hears from, with the names of the other parts. */
export function connectionsOf(map, id) {
  const name = Object.fromEntries(map.layers.flatMap((layer) => layer.nodes.map((node) => [node.id, node.name])))
  return {
    out: map.links.filter((link) => link.from === id).map((link) => ({ id: link.to, name: name[link.to], label: link.label })),
    in: map.links.filter((link) => link.to === id).map((link) => ({ id: link.from, name: name[link.from], label: link.label })),
  }
}

/** The map as plain text, for the Markdown export and for print readers. */
export function architectureToText(map) {
  const lines = []
  for (const layer of map.layers) {
    lines.push(`**${layer.name}**`, '')
    for (const node of layer.nodes) lines.push(`- **${node.name}**: ${node.detail}`)
    lines.push('')
  }
  if (map.links.length) {
    const name = Object.fromEntries(map.layers.flatMap((layer) => layer.nodes.map((node) => [node.id, node.name])))
    lines.push('**Connections**', '')
    for (const link of map.links) lines.push(`- ${name[link.from]} → ${name[link.to]}${link.label ? `: ${link.label}` : ''}`)
  }
  return lines.join('\n').trim()
}
