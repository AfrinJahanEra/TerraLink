import { X } from 'lucide-react'
import { useCallback, useEffect, useMemo, useState } from 'react'
import { useSearchParams } from 'react-router-dom'
import { ReportCard } from './ReportCard'
import { ReportDetail } from '@/features/community/components/ReportDetail'
import { ReportDuplicates } from '@/features/community/components/ReportDuplicates'
import { ReportReview } from '@/features/community/components/ReportReview'
import { ResidentReportModal } from '@/features/community/components/ResidentReportModal'
import { ComparisonModal } from '@/features/compare/ComparisonModal'
import { Button } from '@/shared/components/Button'
import { Toast } from '@/shared/components/Toast'
import { capsule } from '@/shared/components/capsule'
import { REFERENCE_PHOTOS } from '@/data/referencePhotos'
import { useApp } from '@/store/useApp'
import { useNotice } from '@/shared/hooks/useNotice'
import { cn } from '@/shared/utils/cn'
import { describeTaskFollowUp } from '@/features/notifications/communications'

// What needs the manager comes first. Pending and under review are both still waiting for a decision.
const FILTERS = [
  { id: 'review', label: 'To review', match: (report) => report.status === 'pending' || report.status === 'under_review' },
  { id: 'verified', label: 'Verified', match: (report) => report.status === 'verified' },
  { id: 'rejected', label: 'Rejected', match: (report) => report.status === 'rejected' },
  { id: 'all', label: 'All', match: () => true },
]

export function CommunityReportsPage() {
  const { can, sites, communityReports: allReports, enterReport } = useApp()
  // A report merged into another lives on in that one (the server leaves it out already; the local demo keeps it, closed).
  const communityReports = useMemo(() => allReports.filter((report) => !report.mergedInto), [allReports])
  const [searchParams, setSearchParams] = useSearchParams()
  const [statusFilter, setStatusFilter] = useState(() => (communityReports.some(FILTERS[0].match) ? 'review' : 'all'))
  const [comparingId, setComparingId] = useState(null)
  const [residentOpen, setResidentOpen] = useState(false)
  const [notice, showNotice, noticeTone] = useNotice(4000)
  const siteFilter = searchParams.get('site') ?? 'all'
  const selectedId = searchParams.get('report')
  const canReview = can('community.review')
  const canCompare = can('measurement.run')
  // Entering a report for a resident is a server feature (`community.enter`): the local demo has nowhere to mark it as staff-entered.
  const canEnter = can('community.enter') && Boolean(enterReport)

  const counts = useMemo(() => Object.fromEntries(FILTERS.map((filter) => [filter.id, communityReports.filter(filter.match).length])), [communityReports])
  const matchesStatus = FILTERS.find((filter) => filter.id === statusFilter).match
  const visible = useMemo(
    () => communityReports
      .filter((report) => matchesStatus(report) && (siteFilter === 'all' || report.siteId === siteFilter))
      .sort((a, b) => b.createdAt.localeCompare(a.createdAt)),
    [communityReports, siteFilter, matchesStatus],
  )
  // Nothing opens by itself: the list is the page until a report is clicked.
  const selected = communityReports.find((report) => report.id === selectedId) ?? null
  const siteOf = (report) => sites.find((site) => site.id === report?.siteId) ?? null
  const selectedSite = siteOf(selected)
  // The close button floats over the photo; without one, the report starts lower so the button has room.
  const hasPicture = Boolean(selected?.photos.length || REFERENCE_PHOTOS[selected?.siteId])
  const comparing = sites.find((site) => site.id === comparingId) ?? null

  // Stable, so the floating page's Esc listener is not re-added on every render.
  const closeComparison = useCallback(() => setComparingId(null), [])

  function setParam(key, value) {
    const next = new URLSearchParams(searchParams)
    if (value && value !== 'all') next.set(key, value)
    else next.delete(key)
    setSearchParams(next, { replace: true })
  }

  const openReport = (id) => setParam('report', id)
  const closeReport = useCallback(() => setSearchParams((current) => { current.delete('report'); return current }, { replace: true }), [setSearchParams])

  // Escape closes the open report, unless something (such as the satellite comparison) is open over it.
  useEffect(() => {
    if (!selected) return undefined
    const onKeyDown = (event) => { if (event.key === 'Escape' && !document.querySelector('[role="dialog"][aria-modal="true"]')) closeReport() }
    window.addEventListener('keydown', onKeyDown)
    return () => window.removeEventListener('keydown', onKeyDown)
  }, [closeReport, selected])

  function reviewed(message, task = null) {
    showNotice(message)
    task?.followUp.then((logs) => showNotice(describeTaskFollowUp(task.id, logs)))
  }

  return (
    <div className="animate-fade-in space-y-5 pb-8">
      <div className="flex flex-wrap items-center gap-2">
        {FILTERS.map(({ id, label }) => (
          <button key={id} type="button" aria-pressed={statusFilter === id} onClick={() => setStatusFilter(id)} className={capsule(statusFilter === id, 'sm')}>
            {label}<span className={cn('tabular-nums', statusFilter === id ? 'text-slate-500' : 'text-slate-400')}>{counts[id]}</span>
          </button>
        ))}
        {canEnter && <button type="button" onClick={() => setResidentOpen(true)} className="ml-auto inline-flex h-9 shrink-0 items-center rounded-lg bg-brand-700 px-3.5 text-xs font-semibold text-white transition-colors hover:bg-brand-800">New report for a resident</button>}
        <select aria-label="Water body" value={siteFilter} onChange={(event) => setParam('site', event.target.value)} className="ml-auto h-9 rounded-lg border border-slate-200 bg-white px-2.5 text-xs font-medium text-slate-700 outline-none focus:border-brand-400">
          <option value="all">All water bodies</option>
          {sites.map((site) => <option key={site.id} value={site.id}>{site.name}</option>)}
        </select>
      </div>

      {/* Wide screens: the open report sits beside the list. Narrower: it slides in from the right, over the list. */}
      <div className={cn('grid items-start gap-5', selected && 'xl:grid-cols-[minmax(0,1fr)_minmax(400px,0.85fr)]')}>
        <section aria-label="Reports" className="overflow-hidden rounded-xl border border-slate-200 bg-white shadow-card">
          {visible.length ? (
            <div className="divide-y divide-slate-100">
              {visible.map((report) => <ReportCard key={report.id} report={report} siteName={siteOf(report)?.name} active={report.id === selected?.id} onSelect={openReport} />)}
            </div>
          ) : (
            <p className="px-5 py-12 text-center text-xs text-slate-500">{statusFilter === 'review' ? 'Nothing to review right now.' : 'No reports here.'}</p>
          )}
        </section>

        {selected && (
          <>
            <button type="button" aria-label="Close report" onClick={closeReport} className="fixed inset-0 z-[999] cursor-default bg-slate-950/40 xl:hidden" />
            <section aria-label="Report" className="fixed inset-y-0 right-0 z-[1000] flex w-full max-w-lg animate-slide-in flex-col bg-white shadow-pop xl:sticky xl:top-20 xl:z-auto xl:max-h-[calc(100svh-10rem)] xl:w-auto xl:max-w-none xl:animate-fade-in xl:rounded-xl xl:border xl:border-slate-200 xl:shadow-card">
              <button type="button" onClick={closeReport} aria-label="Close" className="absolute right-3 top-3 z-10 grid size-9 place-items-center rounded-full bg-white/90 text-slate-600 shadow-card transition hover:bg-white hover:text-slate-950"><X size={17} /></button>
              {/* Keyed by report, so a newly opened report starts at the top with an empty review. */}
              <div key={selected.id} className={cn('thin-scroll min-h-0 flex-1 overflow-y-auto p-5', !hasPicture && 'pt-14')}>
                <ReportDetail report={selected} siteName={selectedSite?.name} showPrivate>
                  {selectedSite && canCompare && <Button type="button" variant="secondary" onClick={() => setComparingId(selectedSite.id)} className="mt-5 h-10 w-full">View satellite comparison</Button>}
                  <ReportDuplicates
                    report={selected}
                    reports={communityReports}
                    canMerge={canReview}
                    onOpen={openReport}
                    onMerged={(child, parent) => { openReport(parent); showNotice(`${child} was merged into ${parent}.`) }}
                  />
                  {canReview && (
                    <div className="mt-5 border-t border-slate-100 pt-5">
                      <ReportReview report={selected} site={selectedSite} onDone={reviewed} />
                    </div>
                  )}
                </ReportDetail>
              </div>
            </section>
          </>
        )}
      </div>

      {comparing && <ComparisonModal site={comparing} onClose={closeComparison} />}
      <ResidentReportModal key={String(residentOpen)} open={residentOpen} sites={sites} onClose={() => setResidentOpen(false)} onSave={async (report) => {
        const id = await enterReport(report)
        setResidentOpen(false)
        setStatusFilter('review')
        showNotice(`${id} saved for the resident. It is waiting for review.`)
      }} />
      <Toast message={notice} tone={noticeTone} />
    </div>
  )
}
