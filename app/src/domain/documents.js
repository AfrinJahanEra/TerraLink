/** What the Documents page needs to know about a document, apart from drawing it. Pure, so it is tested without a browser. */

/** The words and the dot colour for each stage of a document's life, and why it may not be searchable yet. */
export const DOCUMENT_STATUS = {
  queued: { label: 'Waiting', tone: 'amber' },
  processing: { label: 'Reading', tone: 'sky' },
  ready: { label: 'Ready', tone: 'brandDeep' },
  failed: { label: 'Failed', tone: 'rose' },
}

export const documentStatus = (document) => DOCUMENT_STATUS[document?.status] ?? DOCUMENT_STATUS.failed

/** Still waiting for the server to read it, so the page keeps looking. */
export const isWorking = (document) => document?.status === 'queued' || document?.status === 'processing'

/** A title from a file name: "water_act-2013.pdf" gives "Water act 2013". */
export function fileNameToTitle(name) {
  const base = String(name ?? '').replace(/\.pdf$/i, '').replace(/[_-]+/g, ' ').replace(/\s+/g, ' ').trim()
  return base ? base.charAt(0).toUpperCase() + base.slice(1) : ''
}

/** The file chooser's accept filter lets other files through ("All files"), so the page checks again. */
export const isPdf = (file) => Boolean(file) && (file.type === 'application/pdf' || /\.pdf$/i.test(file.name ?? ''))
