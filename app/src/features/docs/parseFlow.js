/**
 * A ```flow block: a process drawn as lanes (who does it) and numbered steps (when), in a Mermaid-like text.
 *
 *   columns Report | Review | Decide
 *   lane Community member
 *     1 report[Report a problem (photos + map pin)]
 *   lane Project manager
 *     2 review[Review evidence]
 *     3 confirm{Confirmed?}
 *   report --> review
 *   confirm -.->|No| report
 *
 * A box is `step id[Title (detail)]`: [..] a main step, {..} a decision, [[..]] done by TerraLink itself, ([..]) a side path.
 * `a --> b` is an arrow, `a -.-> b` a dashed one (a side path or a return), and `|text|` puts a label on it.
 * Plain functions with no React, so the Node tests run them, and the page draws only what is returned: no HTML.
 */
import { parseBox } from './parseDiagram.js'

const COLUMNS = /^columns?\s+(.+)$/i
const LANE = /^lane\s+(.+)$/i
const NODE = /^(\d{1,2})\s+([A-Za-z][\w-]*)\s*(\[\[(.+)\]\]|\(\[(.+)\]\)|\[(.+)\]|\{(.+)\})$/
const EDGE = /^([A-Za-z][\w-]*)\s*(-->|-\.->)\s*(?:\|([^|]*)\|\s*)?([A-Za-z][\w-]*)$/
const MAX_COLUMNS = 12

export const FLOW_KINDS = {
  step: 'Main step',
  decision: 'Decision',
  auto: 'Automatic (TerraLink)',
  side: 'Side path or return',
}

/** Reads a ```flow block. Never throws: a line it does not understand is listed in `problems` and left out. */
export function parseFlow(source) {
  const columns = []
  const lanes = []
  const nodes = []
  const edges = []
  const problems = []
  const byId = new Map()
  const taken = new Set()
  const lines = String(source ?? '').replace(/\r\n?/g, '\n').split('\n')

  lines.forEach((raw, index) => {
    const line = raw.trim()
    if (!line || line.startsWith('%%')) return
    const where = `line ${index + 1}`
    let found
    if ((found = COLUMNS.exec(line))) {
      columns.splice(0, columns.length, ...found[1].split('|').map((name) => name.trim()).filter(Boolean).slice(0, MAX_COLUMNS))
    } else if ((found = LANE.exec(line))) {
      lanes.push(found[1].trim())
    } else if ((found = NODE.exec(line))) {
      const [, col, id, , auto, side, step, decision] = found
      const column = Number(col)
      if (!lanes.length) lanes.push('')
      const lane = lanes.length - 1
      if (column < 1 || column > MAX_COLUMNS) problems.push(`${where}: step ${col} is not between 1 and ${MAX_COLUMNS}`)
      else if (byId.has(id)) problems.push(`${where}: "${id}" is used twice`)
      else if (taken.has(`${lane}:${column}`)) problems.push(`${where}: lane "${lanes[lane]}" already has a box at step ${column}`)
      else {
        const kind = auto ? 'auto' : side ? 'side' : decision ? 'decision' : 'step'
        const { label, detail } = parseBox(auto ?? side ?? step ?? decision)
        const node = { id, col: column, lane, kind, label, detail }
        nodes.push(node)
        byId.set(id, node)
        taken.add(`${lane}:${column}`)
      }
    } else if ((found = EDGE.exec(line))) {
      edges.push({ from: found[1], to: found[4], dashed: found[2] === '-.->', label: (found[3] ?? '').trim(), where })
    } else {
      problems.push(`${where}: not understood: ${line}`)
    }
  })

  const kept = []
  for (const edge of edges) {
    if (!byId.has(edge.from) || !byId.has(edge.to)) problems.push(`${edge.where}: no box called "${byId.has(edge.from) ? edge.to : edge.from}"`)
    else if (edge.from === edge.to) problems.push(`${edge.where}: an arrow needs two different boxes`)
    else kept.push({ from: edge.from, to: edge.to, dashed: edge.dashed, label: edge.label })
  }
  const width = Math.max(columns.length, ...nodes.map((node) => node.col), 0)
  return { columns, width, lanes, nodes, edges: kept, problems }
}

/** The flow in words: who does what at each step, then every arrow. For screen readers and the Markdown export. */
export function flowToText(flow) {
  const name = new Map(flow.nodes.map((node) => [node.id, node.label]))
  const steps = [...flow.nodes].sort((a, b) => a.col - b.col || a.lane - b.lane).map((node) => {
    const step = flow.columns[node.col - 1] ? `${node.col}. ${flow.columns[node.col - 1]}` : `${node.col}`
    const who = flow.lanes[node.lane] ? `${flow.lanes[node.lane]}: ` : ''
    return `- ${step}: ${who}${node.label}${node.detail ? ` (${node.detail})` : ''}${node.kind === 'decision' ? ', a decision' : ''}`
  })
  const arrows = flow.edges.map((edge) => `- ${name.get(edge.from)} → ${name.get(edge.to)}${edge.label ? ` (${edge.label})` : ''}`)
  return [...steps, ...(arrows.length ? ['', 'Arrows:', ...arrows] : [])].join('\n')
}

// --- where everything goes ------------------------------------------------------------------------------------------------

export const FLOW_SIZE = { label: 118, column: 150, header: 34, lane: 100, boxW: 120, boxH: 58 }

/**
 * Places the boxes on a grid (a lane is a row, a step is a column) and routes every arrow along the gaps: straight when
 * nothing is in the way, otherwise down (or up) into the gap between two lanes, along it, and into the other box. Arrows
 * that share a side of a box get their own point on it, so two lines never run on top of each other.
 */
export function layoutFlow(flow) {
  const S = FLOW_SIZE
  const labelW = flow.lanes.some(Boolean) ? S.label : 0
  const headerH = flow.columns.length ? S.header : 6
  const width = labelW + Math.max(flow.width, 1) * S.column + 8
  const height = headerH + Math.max(flow.lanes.length, 1) * S.lane
  const laneTop = (lane) => headerH + lane * S.lane
  const centre = (node) => ({ x: labelW + (node.col - 0.5) * S.column, y: laneTop(node.lane) + S.lane / 2 })
  const nodes = flow.nodes.map((node) => ({ ...node, ...centre(node) }))
  const byId = new Map(nodes.map((node) => [node.id, node]))
  const filled = new Set(nodes.map((node) => `${node.lane}:${node.col}`))
  const between = (a, b) => Array.from({ length: Math.max(0, Math.abs(b - a) - 1) }, (_, k) => Math.min(a, b) + k + 1)
  const laneClear = (lane, c1, c2) => between(c1, c2).every((col) => !filled.has(`${lane}:${col}`))
  const columnClear = (col, l1, l2) => between(l1, l2).every((lane) => !filled.has(`${lane}:${col}`))

  // 1. Which side each arrow leaves and enters by, and which gap it runs along.
  const routes = flow.edges.map((edge) => {
    const a = byId.get(edge.from)
    const b = byId.get(edge.to)
    if (a.lane === b.lane) {
      if (laneClear(a.lane, a.col, b.col)) {
        const right = b.col > a.col
        return { edge, a, b, shape: 'straight', out: right ? 'right' : 'left', in: right ? 'left' : 'right' }
      }
      return { edge, a, b, shape: 'gap', out: 'top', in: 'top', gap: laneTop(a.lane) }
    }
    const down = b.lane > a.lane
    const out = down ? 'bottom' : 'top'
    const into = down ? 'top' : 'bottom'
    if (a.col === b.col && columnClear(a.col, a.lane, b.lane)) return { edge, a, b, shape: 'straight', out, in: into }
    const nearA = down ? laneTop(a.lane + 1) : laneTop(a.lane)
    const nearB = down ? laneTop(b.lane) : laneTop(b.lane + 1)
    const gap = columnClear(b.col, a.lane, b.lane) || !columnClear(a.col, a.lane, b.lane) ? nearA : nearB
    return { edge, a, b, shape: 'gap', out, in: into, gap }
  })

  // 2. Spread the arrows that share a side of a box, in the order of where their other end is.
  const sides = new Map()
  const use = (node, side, route, end, other) => {
    const key = `${node.id}:${side}`
    if (!sides.has(key)) sides.set(key, [])
    sides.get(key).push({ route, end, order: side === 'left' || side === 'right' ? other.y : other.x })
  }
  routes.forEach((route) => {
    use(route.a, route.out, route, 'start', route.b)
    use(route.b, route.in, route, 'end', route.a)
  })
  for (const [key, list] of sides) {
    const side = key.slice(key.lastIndexOf(':') + 1)
    const step = side === 'left' || side === 'right' ? 10 : 14
    list.sort((p, q) => p.order - q.order)
    list.forEach((item, i) => {
      item.route[`${item.end}Offset`] = (i - (list.length - 1) / 2) * step
      item.route[`${item.end}Shared`] = list.length > 1
    })
  }

  // 3. Arrows running along the same gap get their own line in it.
  const gaps = new Map()
  routes.filter((route) => route.shape === 'gap').forEach((route) => {
    if (!gaps.has(route.gap)) gaps.set(route.gap, [])
    gaps.get(route.gap).push(route)
  })
  for (const list of gaps.values()) {
    list.sort((p, q) => Math.min(p.a.x, p.b.x) - Math.min(q.a.x, q.b.x))
    list.forEach((route, i) => { route.gapY = route.gap + (i - (list.length - 1) / 2) * 7 })
  }

  const port = (node, side, offset) => {
    if (side === 'left') return { x: node.x - S.boxW / 2, y: node.y + offset }
    if (side === 'right') return { x: node.x + S.boxW / 2, y: node.y + offset }
    return { x: node.x + offset, y: node.y + (side === 'top' ? -S.boxH / 2 : S.boxH / 2) }
  }

  const edges = routes.map((route) => {
    let p1 = port(route.a, route.out, route.startOffset)
    let p2 = port(route.b, route.in, route.endOffset)
    let points
    if (route.shape === 'straight') {
      const flat = route.out === 'left' || route.out === 'right'
      // A lone end lines up with the other one, so a straight arrow stays straight.
      if (!route.startShared && route.endShared) p1 = flat ? { ...p1, y: p2.y } : { ...p1, x: p2.x }
      if (!route.endShared && route.startShared) p2 = flat ? { ...p2, y: p1.y } : { ...p2, x: p1.x }
      if (flat ? p1.y === p2.y : p1.x === p2.x) points = [p1, p2]
      else if (flat) { const mx = (p1.x + p2.x) / 2; points = [p1, { x: mx, y: p1.y }, { x: mx, y: p2.y }, p2] }
      else { const my = (p1.y + p2.y) / 2; points = [p1, { x: p1.x, y: my }, { x: p2.x, y: my }, p2] }
    } else {
      points = [p1, { x: p1.x, y: route.gapY }, { x: p2.x, y: route.gapY }, p2]
    }
    points = points.filter((point, i) => i === 0 || point.x !== points[i - 1].x || point.y !== points[i - 1].y)
    return { ...route.edge, points, labelAt: route.edge.label ? labelPoint(points, route.a.x) : null }
  })

  return {
    width,
    height,
    labelW,
    headerH,
    columns: Array.from({ length: Math.max(flow.width, 1) }, (_, i) => ({ n: i + 1, name: flow.columns[i] ?? '', x: labelW + (i + 0.5) * S.column })),
    lanes: (flow.lanes.length ? flow.lanes : ['']).map((name, i) => ({ name, y: laneTop(i), h: S.lane })),
    nodes,
    edges,
  }
}

/**
 * A label sits on the middle of the longest straight piece of its arrow: above it if it runs across, and beside it if it runs
 * up or down, on the outer side of the box it leaves (so it stays clear of any other arrow leaving the same box).
 */
function labelPoint(points, fromX) {
  let best = null
  for (let i = 1; i < points.length; i += 1) {
    const [p, q] = [points[i - 1], points[i]]
    const length = Math.abs(q.x - p.x) + Math.abs(q.y - p.y)
    if (!best || length > best.length) best = { length, x: (p.x + q.x) / 2, y: (p.y + q.y) / 2, upright: p.x === q.x }
  }
  if (!best.upright) return { x: best.x, y: best.y - 5, anchor: 'middle' }
  return best.x < fromX ? { x: best.x - 5, y: best.y, anchor: 'end' } : { x: best.x + 5, y: best.y, anchor: 'start' }
}
