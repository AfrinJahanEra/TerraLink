import { useState } from 'react'
import { Link } from 'react-router-dom'
import { TASK_RESOLUTION } from '@/domain/expenses'
import { REPORT_CATEGORIES, REPORT_STATUS } from '@/domain/reports'
import { TASK_STATUS } from '@/domain/status'
import { REFERENCE_PHOTOS, referenceCredit } from '@/data/referencePhotos'
import { formatDateTime, formatShortDate } from '@/shared/utils/dates'
import { Badge } from '@/shared/components/Badge'
import { Lightbox } from '@/shared/components/Lightbox'
import { PhotoImage } from '@/shared/components/PhotoImage'
import { ReportDescriptions } from './ReportDescriptions'
import { ReporterWhatsApp } from './ReporterWhatsApp'
import { WasteAnalysis } from './WasteAnalysis'

/**
 * One report: a large photo, what was seen, where and when; then `children` (such as the review), the follow-up
 * tasks and, folded away, the history. Without a photo of its own it shows the lake's photo, labelled as such.
 * `showPrivate` adds the reporter's contact details, for reviewers only.
 */
export function ReportDetail({ report, siteName, showPrivate = false, children }) {
  const [lightbox, setLightbox] = useState('')
  const category = REPORT_CATEGORIES[report.category]
  const status = REPORT_STATUS[report.status]
  // Without private access the reporter shows as 'Reporter'; reviewers see the name.
  const actorName = (name) => (showPrivate || name !== report.reporter.name ? name : 'Reporter')
  const contact = [report.reporter.email, report.reporter.contact].filter(Boolean).join(' · ')
  const [first, ...more] = report.photos
  const lakePhoto = first ? null : REFERENCE_PHOTOS[report.siteId]

  return (
    <article>
      {first && (
        <div className="mb-4">
          <div className="aspect-[16/9] overflow-hidden rounded-xl bg-slate-100">
            <PhotoImage photoId={first.id} alt={`Photo 1 for ${report.id}`} onClick={setLightbox} />
          </div>
          {more.length > 0 && (
            <div className="mt-2 grid grid-cols-4 gap-2">
              {more.map((photo, index) => (
                <div key={photo.id} className="aspect-[4/3] overflow-hidden rounded-lg bg-slate-100">
                  <PhotoImage photoId={photo.id} alt={`Photo ${index + 2} for ${report.id}`} onClick={setLightbox} />
                </div>
              ))}
            </div>
          )}
        </div>
      )}
      {lakePhoto && (
        <figure className="mb-4">
          <div className="relative aspect-[16/9] overflow-hidden rounded-xl bg-slate-100">
            <img src={lakePhoto.url} alt={siteName ?? 'The lake'} className="size-full object-cover" />
            {siteName && <span className="absolute bottom-2.5 left-2.5 rounded-full bg-slate-950/60 px-2.5 py-1 text-[11px] font-semibold text-white">{siteName}</span>}
          </div>
          <figcaption className="mt-1.5 text-[10px] leading-4 text-slate-400">Lake photo, not from this report. <a href={lakePhoto.source} target="_blank" rel="noreferrer" className="hover:text-slate-600 hover:underline">{referenceCredit(lakePhoto)}</a></figcaption>
        </figure>
      )}

      <div className="flex items-start justify-between gap-3">
        <div className="min-w-0">
          <h3 className="text-base font-semibold text-slate-950">{category.label}</h3>
          <p className="mt-0.5 text-xs text-slate-400">{report.id}</p>
        </div>
        <Badge tone={status.tone} className="shrink-0">{status.label}</Badge>
      </div>

      <ReportDescriptions report={report} showPrivate={showPrivate} className="mt-4" />

      {report.aiAnalysis?.hasWaste && <WasteAnalysis report={report} siteName={siteName} onOpenPhoto={setLightbox} />}

      <dl className="mt-4 grid grid-cols-[auto_minmax(0,1fr)] gap-x-5 gap-y-1.5 text-xs">
        <dt className="text-slate-400">Place</dt>
        <dd className="text-slate-700">{siteName ?? 'Outside the monitored water bodies'}</dd>
        <dt className="text-slate-400">Seen</dt>
        <dd className="text-slate-700">{formatShortDate(report.observedAt)}</dd>
        {showPrivate && (
          <>
            <dt className="text-slate-400">Reported by</dt>
            <dd className="text-slate-700">{report.reporter.name || 'Anonymous'}{contact && <span className="block text-slate-400">{contact}</span>}<ReporterWhatsApp key={report.id} report={report} siteName={siteName} /></dd>
          </>
        )}
      </dl>

      {children}

      {report.tasks?.length > 0 && (
        <section aria-label="Follow-up" className="mt-5">
          <h4 className="text-xs font-semibold text-slate-900">Follow-up</h4>
          <ul className="mt-2 space-y-1.5">
            {report.tasks.map((task) => (
              <li key={task.id} className="flex items-center justify-between gap-3 rounded-lg bg-slate-50 px-3 py-2 text-xs">
                <span className="min-w-0 truncate font-medium text-slate-800">{showPrivate ? <Link to={`/tasks?task=${task.id}`} className="hover:text-brand-700">{task.title}</Link> : task.title}</span>
                <span className="shrink-0 text-slate-500">{task.resolution ? TASK_RESOLUTION[task.resolution.outcome].label : TASK_STATUS[task.status].label}</span>
              </li>
            ))}
          </ul>
        </section>
      )}

      <details className="group mt-5 border-t border-slate-100 pt-4">
        <summary className="cursor-pointer list-none text-xs font-semibold text-slate-500 hover:text-slate-900 [&::-webkit-details-marker]:hidden">
          <span className="group-open:hidden">Show history</span><span className="hidden group-open:inline">Hide history</span>
        </summary>
        <ol className="mt-3 space-y-3 border-l border-slate-200 pl-4">
          {report.history.map((entry) => (
            <li key={entry.id} className="relative">
              <span className="absolute -left-[21px] top-1 size-2.5 rounded-full border-2 border-white" style={{ backgroundColor: REPORT_STATUS[entry.status].color }} />
              <p className="text-xs font-semibold text-slate-700">{REPORT_STATUS[entry.status].label}<span className="font-normal text-slate-400"> · {actorName(entry.by)} · {formatDateTime(entry.at)}</span></p>
              {entry.note && <p className="mt-0.5 text-[11px] leading-5 text-slate-500">{entry.note}</p>}
            </li>
          ))}
        </ol>
      </details>

      {lightbox && <Lightbox url={lightbox} onClose={() => setLightbox('')} />}
    </article>
  )
}
