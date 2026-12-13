import { LoaderCircle, MapPin, X } from 'lucide-react'
import { useEffect } from 'react'
import { REPORT_CATEGORIES, publicReportStatus } from '@/domain/reports'
import { daysAgoLabel } from '@/domain/duplicates'
import { Badge } from '@/shared/components/Badge'
import { Button } from '@/shared/components/Button'
import { PhotoImage } from '@/shared/components/PhotoImage'

/**
 * Asked before sending when an open report of the same kind is close by: add the photos to it, or send a new report.
 * `busy` is the choice being saved: a report id, or 'new'.
 */
export function SameProblemDialog({ matches, busy, error, onJoin, onNew, onClose }) {
  useEffect(() => {
    const onKey = (event) => { if (event.key === 'Escape' && !busy) onClose() }
    window.addEventListener('keydown', onKey)
    return () => window.removeEventListener('keydown', onKey)
  }, [busy, onClose])

  return (
    <div role="dialog" aria-modal="true" aria-labelledby="same-problem-title" className="fixed inset-0 z-[1200] grid place-items-center overflow-y-auto bg-slate-950/60 p-4 backdrop-blur-sm">
      <div className="w-full max-w-lg rounded-xl bg-white p-5 shadow-pop">
        <div className="flex items-start justify-between gap-3">
          <div>
            <h2 id="same-problem-title" className="text-base font-bold tracking-tight text-slate-950">Someone already reported this</h2>
            <p className="mt-0.5 text-sm text-slate-600">Is it the same problem?</p>
          </div>
          <button type="button" onClick={onClose} disabled={Boolean(busy)} aria-label="Back to my report" className="grid size-8 shrink-0 place-items-center rounded-full text-slate-500 transition hover:bg-slate-100 hover:text-slate-900">
            <X size={17} />
          </button>
        </div>

        <ul className="mt-4 space-y-2.5">
          {matches.map(({ report, metres, daysAgo, sharedTypes }) => {
            const kind = REPORT_CATEGORIES[report.category]
            const Icon = kind?.icon ?? MapPin
            const status = publicReportStatus(report)
            const photo = report.photos?.[0]
            return (
              <li key={report.id} className="flex gap-3 rounded-lg border border-slate-200 p-2.5">
                <div className="size-20 shrink-0 overflow-hidden rounded-md bg-slate-100">
                  {photo
                    ? <PhotoImage photoId={photo.id} alt={`Photo of ${report.id}`} />
                    : <span className="grid size-full place-items-center text-slate-400"><Icon size={22} /></span>}
                </div>
                <div className="min-w-0 flex-1">
                  <p className="flex items-center gap-1.5 text-sm font-semibold text-slate-800"><Icon size={14} className="shrink-0 text-brand-700" />{kind?.label ?? report.category}</p>
                  <p className="mt-0.5 flex items-center gap-1 text-xs text-slate-500">
                    <MapPin size={12} className="shrink-0" />{metres} m away · {daysAgoLabel(daysAgo)} · {report.id}
                  </p>
                  <div className="mt-1.5 flex flex-wrap gap-1.5">
                    {status && <Badge tone={status.tone}>{status.label}</Badge>}
                    {sharedTypes.length > 0 && <Badge tone="brand">Same waste: {sharedTypes.join(', ')}</Badge>}
                  </div>
                  <Button type="button" onClick={() => onJoin(report)} disabled={Boolean(busy)} className="mt-2.5 h-9 w-full text-xs sm:w-auto">
                    {busy === report.id && <LoaderCircle size={14} className="animate-spin" />}Yes, add my photo
                  </Button>
                </div>
              </li>
            )
          })}
        </ul>

        {error && <p role="alert" className="mt-3 text-xs font-medium text-rose-600">{error}</p>}
        <div className="mt-4 flex justify-end border-t border-slate-100 pt-4">
          <Button type="button" variant="secondary" onClick={onNew} disabled={Boolean(busy)} className="h-10">
            {busy === 'new' && <LoaderCircle size={15} className="animate-spin" />}No, this is different
          </Button>
        </div>
      </div>
    </div>
  )
}
