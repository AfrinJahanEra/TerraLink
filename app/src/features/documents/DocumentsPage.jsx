import { FileText, LoaderCircle, RotateCcw, Trash2, Upload } from 'lucide-react'
import { useEffect, useRef, useState } from 'react'
import { documentStatus, fileNameToTitle, isPdf, isWorking } from '@/domain/documents'
import { Badge } from '@/shared/components/Badge'
import { Button } from '@/shared/components/Button'
import { api } from '@/shared/services/api'
import { formatShortDate } from '@/shared/utils/dates'
import { useAction, useLoad } from '@/features/volunteer/useLoad'

const card = 'rounded-2xl border border-slate-200 bg-white shadow-card'
const field = 'h-10 w-full rounded-lg border border-slate-200 bg-white px-3 text-base text-slate-800 outline-none placeholder:text-slate-400 focus:border-brand-400 sm:text-sm'
const POLL_MS = 4000

function AddDocument({ onAdded }) {
  const input = useRef(null)
  const [file, setFile] = useState(null)
  const [form, setForm] = useState({ title: '', publisher: '', source_url: '', licence: '', language: 'en' })
  const action = useAction()
  const set = (key) => (event) => setForm((current) => ({ ...current, [key]: event.target.value }))

  function choose(event) {
    const chosen = event.target.files?.[0] ?? null
    setFile(chosen)
    if (chosen && !form.title.trim()) setForm((current) => ({ ...current, title: fileNameToTitle(chosen.name) }))
  }

  async function submit(event) {
    event.preventDefault()
    if (!file) return
    const added = await action.run(() => api.upload('/admin/documents', 'file', file, form))
    if (!added) return
    setFile(null)
    setForm({ title: '', publisher: '', source_url: '', licence: '', language: 'en' })
    if (input.current) input.current.value = ''
    onAdded()
  }

  const wrongType = file && !isPdf(file)
  return (
    <form onSubmit={submit} className={`${card} space-y-3 p-4`}>
      <div>
        <h2 className="text-sm font-semibold text-slate-900">Add a document</h2>
        <p className="mt-0.5 text-xs text-slate-500">Public PDFs only: laws, official guides, open reports. Their text is sent to Google to answer questions, so never add a private or confidential file.</p>
      </div>
      <label className="block">
        <span className="text-xs font-medium text-slate-700">PDF file</span>
        <input ref={input} type="file" accept="application/pdf,.pdf" onChange={choose} className="mt-1 block w-full text-sm text-slate-600 file:mr-3 file:h-10 file:rounded-lg file:border file:border-slate-200 file:bg-white file:px-4 file:text-sm file:font-semibold file:text-slate-700 hover:file:bg-slate-50" />
      </label>
      {wrongType && <p role="alert" className="text-xs font-medium text-rose-600">That is not a PDF file.</p>}
      <div className="grid gap-3 sm:grid-cols-2">
        <label className="block"><span className="text-xs font-medium text-slate-700">Title</span><input required minLength={2} maxLength={200} value={form.title} onChange={set('title')} placeholder="Bangladesh Water Act 2013" className={`mt-1 ${field}`} /></label>
        <label className="block"><span className="text-xs font-medium text-slate-700">Publisher</span><input maxLength={120} value={form.publisher} onChange={set('publisher')} placeholder="Ministry of Water Resources" className={`mt-1 ${field}`} /></label>
        <label className="block"><span className="text-xs font-medium text-slate-700">Link to the original</span><input type="url" maxLength={500} value={form.source_url} onChange={set('source_url')} placeholder="https://" className={`mt-1 ${field}`} /></label>
        <label className="block"><span className="text-xs font-medium text-slate-700">Licence</span><input maxLength={120} value={form.licence} onChange={set('licence')} placeholder="Public, CC BY 4.0, ..." className={`mt-1 ${field}`} /></label>
        <label className="block"><span className="text-xs font-medium text-slate-700">Language of the text</span>
          <select value={form.language} onChange={set('language')} className={`mt-1 ${field}`}>
            <option value="en">English</option>
            <option value="bn">Bangla</option>
            <option value="mixed">Both</option>
          </select>
        </label>
      </div>
      {action.error && <p role="alert" className="text-xs font-medium text-rose-600">{action.error.message}</p>}
      <Button type="submit" disabled={!file || wrongType || action.busy}>{action.busy ? <LoaderCircle size={15} className="animate-spin" /> : <Upload size={15} />}Add document</Button>
    </form>
  )
}

function Row({ item, busy, onRetry, onRemove }) {
  const status = documentStatus(item)
  return (
    <li className="flex flex-wrap items-start justify-between gap-3 px-4 py-3">
      <span className="flex min-w-0 items-start gap-3">
        <span className="mt-0.5 grid size-8 shrink-0 place-items-center rounded-lg bg-slate-100 text-slate-500"><FileText size={16} /></span>
        <span className="min-w-0">
          <span className="block truncate text-sm font-semibold text-slate-900">{item.title}</span>
          <span className="block truncate text-xs text-slate-500">{[item.publisher, item.licence, item.page_count ? `${item.page_count} pages` : null, item.chunk_count ? `${item.chunk_count} passages` : null, item.relation_count ? `${item.relation_count} links` : null, formatShortDate(item.added_at)].filter(Boolean).join(' · ')}</span>
          {item.error && <span className="mt-1 block text-xs text-rose-600">{item.error}</span>}
        </span>
      </span>
      <span className="flex shrink-0 items-center gap-2">
        <Badge tone={status.tone}>{isWorking(item) && <LoaderCircle size={11} className="animate-spin" />}{status.label}</Badge>
        {item.status === 'failed' && <Button type="button" variant="secondary" className="min-h-9 px-3" disabled={busy} onClick={() => onRetry(item)}><RotateCcw size={14} />Try again</Button>}
        <Button type="button" variant="ghost" className="min-h-9 px-2.5 text-rose-600 hover:bg-rose-50 hover:text-rose-700" disabled={busy} onClick={() => onRemove(item)} aria-label={`Remove ${item.title}`}><Trash2 size={15} /></Button>
      </span>
    </li>
  )
}

/**
 * The admin's library of public documents. The assistant answers questions from these, with the page of each source.
 * A document is read in the background: it shows Waiting, then Reading, then Ready (or Failed, with the reason).
 */
export function DocumentsPage() {
  const list = useLoad(() => api.get('/documents'))
  const change = useAction()
  const [busyId, setBusyId] = useState(null)
  const items = list.data ?? []
  const working = items.some(isWorking)
  // `list` is a new object on every render, so the timer depends on its stable `reload` only: any re-render of the page
  // (the app re-renders often) would otherwise restart the countdown before it ever reached zero.
  const { reload } = list

  // While a file is being read, look again every few seconds; stop when nothing is.
  useEffect(() => {
    if (!working) return undefined
    const timer = window.setInterval(() => { reload() }, POLL_MS)
    return () => window.clearInterval(timer)
  }, [working, reload])

  async function act(item, run) {
    setBusyId(item.id)
    await change.run(run)
    setBusyId(null)
    await list.reload()
  }

  return (
    <div className="animate-fade-in space-y-4 pb-8">
      <header>
        <h1 className="text-xl font-bold tracking-tight text-slate-950 sm:text-2xl">Documents</h1>
        <p className="mt-1 max-w-2xl text-sm text-slate-500">The public documents the assistant can answer from. A question about a law or a guide is answered from these, and every answer shows the page it came from.</p>
      </header>
      <AddDocument onAdded={list.reload} />
      {list.error && <p role="alert" className="text-sm text-rose-700">{list.error}</p>}
      <div className={card}>
        {list.loading && !list.data ? <div className="m-4 h-24 animate-pulse rounded-lg bg-slate-100" /> : items.length === 0 ? <p className="px-5 py-12 text-center text-sm text-slate-500">No documents yet. Add the first one above.</p> : (
          <ul className="divide-y divide-slate-100">
            {items.map((item) => (
              <Row
                key={item.id}
                item={item}
                busy={busyId === item.id}
                onRetry={(doc) => act(doc, () => api.post(`/admin/documents/${doc.id}/retry`))}
                onRemove={(doc) => { if (window.confirm(`Remove “${doc.title}”? The assistant will stop using it.`)) act(doc, () => api.request('DELETE', `/admin/documents/${doc.id}`)) }}
              />
            ))}
          </ul>
        )}
      </div>
      {change.error && <p role="alert" className="text-xs font-medium text-rose-600">{change.error.message}</p>}
    </div>
  )
}
