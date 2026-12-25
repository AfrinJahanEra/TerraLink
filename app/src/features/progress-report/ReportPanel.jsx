import { Download, LoaderCircle, Send } from 'lucide-react'
import { useEffect, useMemo, useState } from 'react'
import { useApp } from '@/store/useApp'
import { useNotice } from '@/shared/hooks/useNotice'
import { resolveEmailSetup } from '@/shared/services/email'
import { getReportsLink } from '@/shared/utils/links'
import { downloadReportPdf, reportPdfAttachment } from '@/features/progress-report/services/reportPdf'
import { buildReportData, buildReportEmailSummary } from '@/features/progress-report/utils/reportData'
import { apiMode } from '@/shared/services/api'
import { reportPeriod, reportScope } from '@/features/progress-report/utils/reportDocument'
import { buildReportEmailHtml, reportEmailSubject } from '@/features/progress-report/utils/reportEmail'
import { addDays, todayInDhaka } from '@/shared/utils/dates'
import { Toast } from '@/shared/components/Toast'
import { ReportPreview } from '@/features/progress-report/components/ReportPreview'
import { ShareReportModal } from '@/features/progress-report/components/ShareReportModal'

const field = 'h-9 rounded-lg border border-slate-200 bg-white px-3 text-base text-slate-700 outline-none focus:border-brand-400 sm:text-xs'

/**
 * The progress report tab of the Report & settings page: pick the lake and the dates, and the report is built from
 * the current records straight away. Download it as a PDF, or send it by email with the PDF attached.
 */
export function ReportPanel() {
  const { role, can, sites, tasks, decisions, expenses, siteBudgets, communityReports, teamMembers, shareReport } = useApp()
  const [siteId, setSiteId] = useState('all')
  const [from, setFrom] = useState(addDays(todayInDhaka(), -45))
  const [to, setTo] = useState(todayInDhaka())
  const [sendOpen, setSendOpen] = useState(false)
  const [sendVersion, setSendVersion] = useState(0)
  const [attachment, setAttachment] = useState(null)
  const [attachmentError, setAttachmentError] = useState('')
  const [downloading, setDownloading] = useState(false)
  const [notice, showNotice, noticeTone] = useNotice(3500)
  const [emailSetup, setEmailSetup] = useState({ configured: false, checking: true, missing: [] })

  useEffect(() => {
    let active = true
    resolveEmailSetup().then((setup) => { if (active) setEmailSetup(setup) })
    return () => { active = false }
  }, [])

  const valid = Boolean(siteId && from && to && from <= to)
  const report = useMemo(() => (valid ? buildReportData({ sites, tasks, decisions, expenses, siteBudgets, communityReports, siteId, from, to, sample: !apiMode }) : null), [communityReports, decisions, expenses, from, siteBudgets, siteId, sites, tasks, to, valid])
  const title = report ? `${reportScope(report)}, ${reportPeriod(report)}` : ''

  async function download() {
    setDownloading(true)
    try {
      showNotice(`Saved ${await downloadReportPdf(report)}`)
    } catch (error) {
      showNotice(error instanceof Error ? `The PDF could not be created: ${error.message}` : 'The PDF could not be created.', 'error')
    } finally {
      setDownloading(false)
    }
  }

  async function openSend() {
    setSendVersion((version) => version + 1)
    setAttachment(null)
    setAttachmentError('')
    setSendOpen(true)
    try {
      setAttachment(await reportPdfAttachment(report))
    } catch (error) {
      setAttachmentError(error instanceof Error ? `The PDF could not be created: ${error.message}` : 'The PDF could not be created.')
    }
  }

  async function send(recipient, note) {
    const [log] = await shareReport({
      recipients: [recipient],
      title,
      subject: reportEmailSubject(report),
      summary: buildReportEmailSummary(report),
      note,
      attachment,
      html: (member) => buildReportEmailHtml({ report, recipientName: member.name.includes('@') ? '' : member.name, note, filename: attachment.filename, link: getReportsLink() }),
    })
    return log
  }

  return (
    <>
      {/* Phones: the lake and the two buttons on one row, the dates under them. Wider: one row. */}
      <div className="flex shrink-0 flex-wrap items-center gap-2 border-b border-slate-200 bg-white px-4 py-2.5 sm:px-5">
        <select value={siteId} onChange={(event) => setSiteId(event.target.value)} aria-label="Lake" className={`${field} min-w-0 flex-1 sm:w-56 sm:flex-none`}>
          <option value="all">All lakes</option>
          {sites.map((site) => <option key={site.id} value={site.id}>{site.name}</option>)}
        </select>
        <div className="order-last grid w-full grid-cols-2 gap-2 sm:order-none sm:flex sm:w-auto">
          <input type="date" value={from} max={to} onChange={(event) => setFrom(event.target.value)} aria-label="From" className={field} />
          <input type="date" value={to} min={from} onChange={(event) => setTo(event.target.value)} aria-label="To" className={field} />
        </div>
        <div className="flex gap-2 sm:ml-auto">
          <button type="button" onClick={download} disabled={!report || downloading} aria-label="Download PDF" className="inline-flex h-9 items-center gap-1.5 rounded-lg border border-slate-200 bg-white px-3 text-xs font-semibold text-slate-700 transition-colors hover:bg-slate-50 disabled:opacity-50">
            {downloading ? <LoaderCircle size={15} className="animate-spin" /> : <Download size={15} className="text-slate-500" />}<span className="hidden sm:inline">{downloading ? 'Preparing…' : 'Download PDF'}</span>
          </button>
          {can('reports.share') && <button type="button" onClick={openSend} disabled={!report} className="inline-flex h-9 items-center gap-1.5 rounded-lg bg-brand-700 px-3.5 text-xs font-semibold text-white transition-colors hover:bg-brand-800 disabled:opacity-50"><Send size={14} />Send</button>}
        </div>
      </div>

      <div className="thin-scroll min-h-0 flex-1 overflow-y-auto p-3 sm:p-6">
        {report ? <ReportPreview report={report} /> : <p className="py-16 text-center text-xs text-slate-500">Choose a start date before the end date.</p>}
      </div>

      <ShareReportModal
        key={sendVersion}
        open={sendOpen && Boolean(report)}
        title={title}
        subject={report ? reportEmailSubject(report) : ''}
        attachment={attachment}
        attachmentError={attachmentError}
        emailSetup={emailSetup}
        members={teamMembers}
        currentUserEmail={role.user.email}
        onClose={() => setSendOpen(false)}
        onSend={send}
      />
      <Toast message={notice} tone={noticeTone} />
    </>
  )
}
