/**
 * The text of a ```diagram block, read into rows of boxes. Each line is one row and `->` joins the boxes on it with an
 * arrow; a line with only `|` draws an arrow down to the next row. A box is `Label` or `Label (smaller detail)`.
 *
 *   Browser (React) -> API (FastAPI) -> Database (Postgres)
 *   |
 *   API (FastAPI) -> Models (ONNX)
 */

/** `Report (resident, photo + map pin)` becomes { label: 'Report', detail: 'resident, photo + map pin' }. */
export function parseBox(text) {
  const value = String(text ?? '').trim()
  const found = /^(.*?)\s*\((.*)\)\s*$/.exec(value)
  return found && found[1] ? { label: found[1].trim(), detail: found[2].trim() } : { label: value, detail: '' }
}

export function parseDiagram(source) {
  const rows = []
  for (const raw of String(source ?? '').split('\n')) {
    const line = raw.trim()
    if (!line) continue
    if (line === '|') {
      if (rows.length && rows.at(-1).type !== 'down') rows.push({ type: 'down' })
      continue
    }
    const boxes = line.split('->').map(parseBox).filter((box) => box.label)
    if (boxes.length) rows.push({ type: 'row', boxes })
  }
  while (rows.at(-1)?.type === 'down') rows.pop() // an arrow with nothing under it
  return rows
}

/** The diagram as plain text, for the Markdown export. */
export function diagramToText(rows) {
  return rows
    .map((row) => (row.type === 'down' ? '    |\n    v' : row.boxes.map((box) => (box.detail ? `[${box.label}: ${box.detail}]` : `[${box.label}]`)).join(' --> ')))
    .join('\n')
}
