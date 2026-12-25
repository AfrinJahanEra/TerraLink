import { ChevronDown } from 'lucide-react'
import { useEffect, useMemo, useState } from 'react'
import { Link, useSearchParams } from 'react-router-dom'
import { Lightbox } from '@/shared/components/Lightbox'
import { PhotoImage } from '@/shared/components/PhotoImage'
import { ReportThumb } from './ReportCard'
import { ReportDescriptions } from '@/features/community/components/ReportDescriptions'
import { ReportProgress } from '@/features/community/components/ReportProgress'
import { WasteAnalysis } from '@/features/community/components/WasteAnalysis'
import { Badge } from '@/shared/components/Badge'
import { TASK_RESOLUTION } from '@/domain/expenses'
import { publicReportStatus, REPORT_CATEGORIES, REPORT_STATUS } from '@/domain/reports'
import { TASK_STATUS } from '@/domain/status'
import { REFERENCE_PHOTOS, referenceCredit } from '@/data/referencePhotos'
import { useT } from '@/shared/i18n/useT'
import { useApp } from '@/store/useApp'
import { cn } from '@/shared/utils/cn'
import { formatDateTime, formatShortDate } from '@/shared/utils/dates'

const FILTERS = [
  ['all', 'All', () => true],
  ['mine', 'Yours', (report, mine) => mine.has(report.id)],
  ['review', 'In review', (report) => !report.resolved && (report.status === 'pending' || report.status === 'under_review')],
  ['confirmed', 'Confirmed', (report) => report.status === 'verified' && !report.resolved],
  ['fixed', 'Fixed', (report) => report.resolved],
]

/** The report itself: its photos (or the lake's photo, labelled), what was seen, where and when. */
function ReportEvidence({ report, siteName }) {
  const { t } = useT()
  const [lightbox, setLightbox] = useState('')
  const [first, ...more] = report.photos
  const lakePhoto = first ? null : REFERENCE_PHOTOS[report.siteId]

  return (
    <section aria-label="Report" className="min-w-0">
      {first ? (
        <>
          <div className="aspect-[4/3] overflow-hidden rounded-xl bg-slate-200 sm:aspect-[16/9]">
            <PhotoImage photoId={first.id} alt={`Photo 1 for ${report.id}`} onClick={setLightbox} />
          </div>
          {more.length > 0 && (
            <div className="mt-2 grid grid-cols-4 gap-2">
              {more.map((photo, index) => (
                <div key={photo.id} className="aspect-[4/3] overflow-hidden rounded-lg bg-slate-200">
                  <PhotoImage photoId={photo.id} alt={`Photo ${index + 2} for ${report.id}`} onClick={setLightbox} />
                </div>
              ))}
            </div>
          )}
        </>
      ) : lakePhoto ? (
        <figure>
          <div className="aspect-[4/3] overflow-hidden rounded-xl bg-slate-200 sm:aspect-[16/9]">
            <img src={lakePhoto.url} alt={siteName ?? 'The lake'} className="size-full object-cover" />
          </div>
          <figcaption className="mt-1.5 text-[10px] leading-4 text-slate-400">Lake photo, not from this report. <a href={lakePhoto.source} target="_blank" rel="noreferrer" className="hover:text-slate-600 hover:underline">{referenceCredit(lakePhoto)}</a></figcaption>
        </figure>
      ) : (
        <div className="grid aspect-[16/10] place-items-center rounded-xl bg-slate-200 text-xs text-slate-500">{t('No photo')}</div>
      )}

      <ReportDescriptions report={report} className="mt-3" />
      <dl className="mt-3 grid grid-cols-[auto_minmax(0,1fr)] gap-x-5 gap-y-1 text-xs">
        <dt className="text-slate-400">{t('Place')}</dt>
        <dd className="text-slate-700">{siteName ?? 'Outside the monitored water bodies'}</dd>
        <dt className="text-slate-400">{t('Seen')}</dt>
        <dd className="text-slate-700">{formatShortDate(report.observedAt)}</dd>
        <dt className="text-slate-400">{t('Number')}</dt>
        <dd className="text-slate-700">{report.id}</dd>
      </dl>
      {report.aiAnalysis?.hasWaste && <WasteAnalysis report={report} siteName={siteName} onOpenPhoto={setLightbox} />}
      {lightbox && <Lightbox url={lightbox} onClose={() => setLightbox('')} />}
    </section>
  )
}

/** Where the report stands: the status in words, the steps, any follow-up work and every update, newest first. */
function ReportStatusPanel({ report, mine }) {
  const status = publicReportStatus(report)
  // Only reviewers see who sent a report: everyone else sees 'Reporter', and the sender sees 'You'.
  const actor = (name) => (name === report.reporter.name ? (mine ? 'You' : 'Reporter') : name)

  return (
    <section aria-label="Status" className="min-w-0 self-start rounded-xl bg-white p-4 ring-1 ring-slate-200">
      <h3 className="text-base font-semibold text-slate-950">{status.label}</h3>
      <p className="mt-0.5 text-xs leading-5 text-slate-500">{status.text}</p>
      <div className="mt-4"><ReportProgress report={report} /></div>

      {report.tasks?.length > 0 && (
        <>
          <h4 className="mt-5 text-xs font-semibold text-slate-900">Work on it</h4>
          <ul className="mt-2 space-y-1.5">
            {report.tasks.map((task) => (
              <li key={task.id} className="flex items-center justify-between gap-3 rounded-lg bg-slate-50 px-3 py-2 text-xs">
                <span className="min-w-0 truncate font-medium text-slate-800">{task.title}</span>
                <span className="shrink-0 text-slate-500">{task.resolution ? TASK_RESOLUTION[task.resolution.outcome].label : TASK_STATUS[task.status].label}</span>
              </li>
            ))}
          </ul>
        </>
      )}

      <h4 className="mt-5 text-xs font-semibold text-slate-900">Updates</h4>
      <ol className="mt-2 space-y-3 border-l border-slate-200 pl-4">
        {[...report.history].reverse().map((entry) => (
          <li key={entry.id} className="relative">
            <span className="absolute -left-[21px] top-1 size-2.5 rounded-full border-2 border-white" style={{ backgroundColor: REPORT_STATUS[entry.status].color }} />
            <p className="text-xs font-semibold text-slate-700">{REPORT_STATUS[entry.status].label}<span className="font-normal text-slate-400"> · {actor(entry.by)} · {formatDateTime(entry.at)}</span></p>
            {entry.note && <p className="mt-0.5 text-[11px] leading-5 text-slate-500">{entry.note}</p>}
          </li>
        ))}
      </ol>
    </section>
  )
}

function ReportRow({ report, siteName, mine, open, onToggle }) {
  const status = publicReportStatus(report)
  const panelId = `report-panel-${report.id}`
  return (
    <li id={`report-${report.id}`} className="scroll-mt-20">
      <button
        type="button"
        aria-expanded={open}
        aria-controls={panelId}
        onClick={() => onToggle(report.id)}
        className={cn('flex w-full items-center gap-3 px-3 py-3 text-left transition hover:bg-slate-50 sm:px-4', open && 'bg-slate-50')}
      >
        <ReportThumb report={report} className="size-12 sm:size-14" />
        <span className="min-w-0 flex-1">
          <span className="flex items-center gap-2">
            <span className="truncate text-[13.5px] font-semibold text-slate-900">{REPORT_CATEGORIES[report.category].label}</span>
            {mine && <span className="shrink-0 rounded bg-brand-50 px-1.5 py-0.5 text-[10px] font-semibold text-brand-700">Yours</span>}
          </span>
          <span className="mt-0.5 block truncate text-xs text-slate-500">{report.description}</span>
          <span className="mt-0.5 block truncate text-[11px] text-slate-400">{siteName ?? 'Other place'} · {formatShortDate(report.observedAt)}</span>
        </span>
        <Badge tone={status.tone} className="shrink-0 px-2 py-0.5 text-[10px] sm:text-[11px]">{status.label}</Badge>
        <ChevronDown size={16} aria-hidden="true" className={cn('shrink-0 text-slate-400 transition', open && 'rotate-180')} />
      </button>
      {open && (
        <div id={panelId} className="grid animate-fade-in gap-4 border-t border-slate-100 bg-slate-50/70 p-3 sm:p-4 lg:grid-cols-2 lg:gap-5">
          <ReportEvidence report={report} siteName={siteName} />
          <ReportStatusPanel report={report} mine={mine} />
        </div>
      )}
    </li>
  )
}

/**
 * Every community report, newest first, for anyone. A row opens in place: the report with its photo on the left,
 * where it stands on the right. Reports sent from this device are marked Yours and have their own filter.
 */
export function ExplorePage() {
  const { sites, communityReports, myReportIds } = useApp()
  const { t } = useT()
  const [searchParams, setSearchParams] = useSearchParams()
  // Yours: sent or joined from this device. A report merged into another is followed through that one, which the server marks.
  const mine = useMemo(() => {
    const mergedInto = new Map(communityReports.filter((report) => report.mergedInto).map((report) => [report.id, report.mergedInto]))
    const followed = communityReports.filter((report) => report.yours).map((report) => report.id)
    return new Set([...myReportIds.map((id) => mergedInto.get(id) ?? id), ...followed])
  }, [communityReports, myReportIds])
  const filters = FILTERS.filter(([id]) => id !== 'mine' || mine.size > 0)
  const filter = filters.find(([id]) => id === searchParams.get('show')) ?? filters[0]
  const openId = searchParams.get('report')
  const siteName = (id) => sites.find((site) => site.id === id)?.name

  const reports = useMemo(() => communityReports.filter((report) => !report.mergedInto).sort((a, b) => b.createdAt.localeCompare(a.createdAt)), [communityReports])
  const shown = reports.filter((report) => filter[2](report, mine))

  function setParam(key, value) {
    setSearchParams((params) => {
      const next = new URLSearchParams(params)
      if (value) next.set(key, value)
      else next.delete(key)
      return next
    }, { replace: true })
  }

  // Bring an opened report into view when its row has drifted off screen or sits low on it.
  useEffect(() => {
    if (!openId) return
    const row = document.getElementById(`report-${openId}`)
    const top = row?.getBoundingClientRect().top
    if (row && (top < 64 || top > window.innerHeight * 0.45)) row.scrollIntoView({ behavior: 'smooth', block: 'start' })
  }, [openId])

  return (
    <div className="flex flex-1 animate-fade-in flex-col gap-3">
      <h1 className="text-xl font-bold tracking-tight text-slate-950">{t('Community reports')}</h1>

      <div className={cn('grid gap-1.5 sm:gap-2', filters.length === 5 ? 'grid-cols-5' : 'grid-cols-4')}>
        {filters.map(([id, label, test]) => (
          <button
            key={id}
            type="button"
            aria-pressed={filter[0] === id}
            onClick={() => setParam('show', id === 'all' ? '' : id)}
            className={cn(
              'min-w-0 rounded-xl border bg-white px-2 py-2 text-left shadow-card transition sm:px-3.5 sm:py-2.5',
              filter[0] === id ? 'border-brand-600 ring-1 ring-brand-600' : 'border-slate-200 hover:border-slate-300',
            )}
          >
            <span className="block text-base font-bold leading-6 tracking-tight text-slate-900 sm:text-lg">{reports.filter((report) => test(report, mine)).length}</span>
            <span className="block truncate text-[10.5px] font-medium text-slate-500 sm:text-[11px]">{label}</span>
          </button>
        ))}
      </div>

      <section aria-label={filter[1]} className="overflow-hidden rounded-xl border border-slate-200 bg-white shadow-card">
        {shown.length ? (
          <ul className="divide-y divide-slate-100">
            {shown.map((report) => (
              <ReportRow
                key={report.id}
                report={report}
                siteName={siteName(report.siteId)}
                mine={mine.has(report.id)}
                open={report.id === openId}
                onToggle={(id) => setParam('report', id === openId ? '' : id)}
              />
            ))}
          </ul>
        ) : (
          <p className="px-5 py-12 text-center text-xs text-slate-500">
            No reports here. <Link to="/report" className="font-semibold text-brand-700 hover:underline">Report a problem</Link>
          </p>
        )}
      </section>
    </div>
  )
}
