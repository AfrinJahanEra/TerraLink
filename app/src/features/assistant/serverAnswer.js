/**
 * The server's answer (POST /assistant/ask, `AskOut`) in the shape the chat shows. Pure, so it is tested without a
 * browser. The local rule engine (engine/assistantEngine.js) produces the same shape, which is why the chat can use either.
 */

/** One answer from the server as the chat's answer object. `document` carries what the public documents say, with sources. */
export function answerFromServer(out) {
  return {
    title: out.title ?? 'Answer',
    lines: out.lines ?? [],
    bullets: out.bullets ?? [],
    table: out.table ?? null,
    sources: out.sources ?? [],
    access: out.access ?? 'public',
    followUps: [],
    photos: [],
    document: out.document ?? null,
  }
}

/**
 * A document answer's text cut into plain pieces and citation numbers, so the chat can show each number as a small
 * mark: "Needs a permit [1]." gives [{ text: 'Needs a permit ' }, { cite: 1 }, { text: '.' }]. Only numbers of real
 * sources (`numbers`) become marks, so a "[5]" the author wrote as part of the text stays text.
 */
export function splitCitations(text, numbers = []) {
  const whole = String(text ?? '')
  const known = new Set(numbers)
  const parts = []
  let last = 0
  for (const match of whole.matchAll(/\[(\d{1,2})\]/g)) {
    if (!known.has(Number(match[1]))) continue
    if (match.index > last) parts.push({ text: whole.slice(last, match.index) })
    parts.push({ cite: Number(match[1]) })
    last = match.index + match[0].length
  }
  if (last < whole.length) parts.push({ text: whole.slice(last) })
  return parts
}

/** "p. 14", or "pp. 3–5" for a passage that runs over pages. */
export function pagesLabel(citation) {
  return citation.page_start === citation.page_end
    ? `p. ${citation.page_start}`
    : `pp. ${citation.page_start}–${citation.page_end}`
}

/** The link that opens a PDF at a page. Browsers' built-in PDF viewers read `#page=N`. */
export function pageUrl(url, page) {
  return `${url}#page=${page}`
}
