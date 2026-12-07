import { CalendarDays, MapPin } from 'lucide-react'
import { useState } from 'react'
import { publicReportStatus, REPORT_CATEGORIES } from '../../constants/reports'
import { cn } from '../../utils/cn'
import { formatShortDate } from '../../utils/reports'
import { Badge } from '../ui/Badge'
import { Lightbox } from './Lightbox'
import { PhotoImage } from './PhotoImage'
import { ReportThumb } from './ReportCard'

/** One report in the public list: what, where, when and its status in plain words. */
export function PublicReportCard({ report, siteName, active = false, onSelect }) {
  const status = publicReportStatus(report)
  return (
    <button type="button" onClick={() => onSelect(report.id)} className={cn('flex w-full items-center gap-3 px-4 py-3 text-left transition hover:bg-slate-50', active && 'bg-slate-50')}>
      <ReportThumb report={report} className="size-12" />
      <span className="min-w-0 flex-1">
        <span className="flex items-center justify-between gap-2">
          <span className="truncate text-xs font-semibold text-slate-800">{REPORT_CATEGORIES[report.category].label}</span>
          <Badge tone={status.tone} className="shrink-0 px-2 py-0.5 text-[10px]">{status.label}</Badge>
        </span>
        <span className="mt-1 block truncate text-[11px] text-slate-500">{siteName ?? 'Other location'} · {formatShortDate(report.observedAt)}</span>
      </span>
    </button>
  )
}

/** A report as the public sees it: photos, what was seen, where and when, and what is happening now. */
export function PublicReportDetail({ report, siteName }) {
  const [lightbox, setLightbox] = useState('')
  const status = publicReportStatus(report)

  return (
    <div>
      <div className="flex items-start gap-2 pr-8">
        <h3 className="text-base font-semibold text-slate-900">{REPORT_CATEGORIES[report.category].label}</h3>
        <Badge tone={status.tone} className="mt-0.5 shrink-0 px-2 py-0.5 text-[10px]">{status.label}</Badge>
      </div>
      <p className="mt-1.5 flex flex-wrap items-center gap-x-3 gap-y-1 text-[11px] text-slate-500">
        <span className="inline-flex items-center gap-1"><MapPin size={12} />{siteName ?? 'Other location'}</span>
        <span className="inline-flex items-center gap-1"><CalendarDays size={12} />Seen {formatShortDate(report.observedAt)}</span>
      </p>

      {report.photos.length > 0 && (
        <div className="mt-3 grid grid-cols-3 gap-2">
          {report.photos.map((photo, index) => (
            <div key={photo.id} className="aspect-[4/3] overflow-hidden rounded-lg bg-slate-100">
              <PhotoImage photoId={photo.id} alt={`Photo ${index + 1} of the problem`} onClick={setLightbox} />
            </div>
          ))}
        </div>
      )}

      <p className="mt-3 text-sm leading-6 text-slate-700">{report.description}</p>

      <div className="mt-4 rounded-lg bg-slate-50 px-3 py-2.5">
        <p className="text-[11px] font-semibold text-slate-500">What is happening</p>
        <p className="mt-0.5 text-xs leading-5 text-slate-800">{status.text}</p>
      </div>

      {lightbox && <Lightbox url={lightbox} onClose={() => setLightbox('')} />}
    </div>
  )
}
