import { useState } from 'react'
import { Button } from '@/shared/components/Button'
import { draftReporterMessage, sendReporterMessage } from '../services/reporterMessage'
import { whatsappLink, whatsappNumber } from '../utils/whatsapp'

/**
 * For reviewers: drafts an update to the resident about their lake and report (by Gemini with the server, otherwise the
 * template), lets the manager edit it, and opens WhatsApp with it typed in. Shown only for a Bangladeshi mobile number.
 * When the server has n8n set up, Send hands the message the manager has read to n8n, which sends it on WhatsApp.
 */
export function ReporterWhatsApp({ report, siteName }) {
  const number = whatsappNumber(report.reporter?.contact)
  const [draft, setDraft] = useState(null)
  const [message, setMessage] = useState('')
  const [busy, setBusy] = useState(false)
  const [sending, setSending] = useState(false)
  const [sent, setSent] = useState(false)
  const [error, setError] = useState('')

  if (!number) return null

  async function write() {
    setBusy(true)
    setError('')
    setSent(false)
    try {
      const result = await draftReporterMessage(report, siteName)
      setDraft(result)
      setMessage(result.message)
    } catch (reason) {
      setError(reason?.message || 'The message could not be written.')
    } finally {
      setBusy(false)
    }
  }

  async function send() {
    setSending(true)
    setError('')
    try {
      await sendReporterMessage(report, message.trim())
      setSent(true)
    } catch (reason) {
      setError(reason?.message || 'The message could not be sent. Open WhatsApp instead.')
    } finally {
      setSending(false)
    }
  }

  if (!draft) {
    return (
      <div className="mt-2">
        <Button type="button" variant="secondary" className="min-h-8 px-3 text-xs" onClick={write} disabled={busy}>{busy ? 'Writing…' : 'WhatsApp update'}</Button>
        {error && <p role="alert" className="mt-1 text-[11px] text-rose-600">{error}</p>}
      </div>
    )
  }

  return (
    <div className="mt-2 rounded-lg border border-slate-200 p-3">
      <label htmlFor={`whatsapp-${report.id}`} className="text-[11px] font-semibold text-slate-500">{draft.source === 'ai' ? 'AI draft · no personal details sent to AI' : 'Draft'}</label>
      <textarea id={`whatsapp-${report.id}`} value={message} onChange={(event) => { setMessage(event.target.value); setSent(false) }} rows={5} className="mt-1 w-full resize-y rounded-lg border border-slate-200 px-3 py-2 text-xs leading-5 text-slate-700 outline-none focus:border-brand-400" />
      {sent && <p role="status" className="mt-1 text-[11px] font-semibold text-brand-700">Sent to n8n · goes out on WhatsApp shortly</p>}
      {error && <p role="alert" className="mt-1 text-[11px] text-rose-600">{error}</p>}
      <div className="mt-2 flex flex-wrap justify-end gap-2">
        <Button type="button" variant="ghost" className="min-h-8 px-3 text-xs" onClick={() => setDraft(null)}>Cancel</Button>
        <Button type="button" variant="secondary" className="min-h-8 px-3 text-xs" onClick={write} disabled={busy}>{busy ? 'Writing…' : 'Rewrite'}</Button>
        {draft.can_send && (
          <Button type="button" className="min-h-8 px-3 text-xs" onClick={send} disabled={!message.trim() || sending || sent}>{sending ? 'Sending…' : sent ? 'Sent' : 'Send'}</Button>
        )}
        {message.trim()
          ? <Button as="a" href={whatsappLink(number, message)} target="_blank" rel="noopener noreferrer" variant={draft.can_send ? 'secondary' : undefined} className="min-h-8 px-3 text-xs">Open WhatsApp</Button>
          : <Button type="button" variant={draft.can_send ? 'secondary' : undefined} className="min-h-8 px-3 text-xs" disabled>Open WhatsApp</Button>}
      </div>
    </div>
  )
}
