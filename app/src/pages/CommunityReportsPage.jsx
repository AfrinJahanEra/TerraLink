import { useCallback, useMemo, useState } from 'react'
import { useSearchParams } from 'react-router-dom'
import { ReportCard } from '../components/community/ReportCard'
import { ReportDetail } from '../components/community/ReportDetail'
import { ReportReview } from '../components/community/ReportReview'
import { ComparisonModal } from '../components/compare/ComparisonModal'
import { Button } from '../components/ui/Button'
import { Toast } from '../components/ui/Toast'
import { capsule } from '../components/ui/capsule'
import { useApp } from '../hooks/useApp'
import { useNotice } from '../hooks/useNotice'
import { cn } from '../utils/cn'
import { describeTaskFollowUp } from '../utils/communications'

/** XL is where the list and the report sit side by side; below it the report follows the list. */
const SIDE_BY_SIDE = '(min-width: 1280px)'

// What needs the manager comes first. Pending and under review are both still waiting for a decision.
const FILTERS = [
  { id: 'review', label: 'To review', match: (report) => report.status === 'pending' || report.status === 'under_review' },
  { id: 'verified', label: 'Verified', match: (report) => report.status === 'verified' },
  { id: 'rejected', label: 'Rejected', match: (report) => report.status === 'rejected' },
  { id: 'all', label: 'All', match: () => true },
]

export function CommunityReportsPage() {
  const { can, sites, communityReports } = useApp()
  const [searchParams, setSearchParams] = useSearchParams()
  const [statusFilter, setStatusFilter] = useState(() => (communityReports.some(FILTERS[0].match) ? 'review' : 'all'))
  const [comparingId, setComparingId] = useState(null)
  const [notice, showNotice] = useNotice(4000)
  const siteFilter = searchParams.get('site') ?? 'all'
  const selectedId = searchParams.get('report')
  const canReview = can('community.review')
  const canCompare = can('measurement.run')

  const counts = useMemo(() => Object.fromEntries(FILTERS.map((filter) => [filter.id, communityReports.filter(filter.match).length])), [communityReports])
  const matchesStatus = FILTERS.find((filter) => filter.id === statusFilter).match
  const visible = useMemo(
    () => communityReports
      .filter((report) => matchesStatus(report) && (siteFilter === 'all' || report.siteId === siteFilter))
      .sort((a, b) => b.createdAt.localeCompare(a.createdAt)),
    [communityReports, siteFilter, matchesStatus],
  )
  // The newest report opens by itself, so the side panel is never empty.
  const selected = communityReports.find((report) => report.id === selectedId) ?? visible[0] ?? null
  const siteOf = (report) => sites.find((site) => site.id === report?.siteId) ?? null
  const selectedSite = siteOf(selected)
  const comparing = sites.find((site) => site.id === comparingId) ?? null

  // Stable, so the floating page's Esc listener is not re-added on every render.
  const closeComparison = useCallback(() => setComparingId(null), [])

  function setParam(key, value) {
    const next = new URLSearchParams(searchParams)
    if (value && value !== 'all') next.set(key, value)
    else next.delete(key)
    setSearchParams(next, { replace: true })
  }

  function openReport(id) {
    setParam('report', id)
    // On narrow screens the report is below the list: bring it into view.
    if (!window.matchMedia(SIDE_BY_SIDE).matches) window.requestAnimationFrame(() => document.getElementById('report-side')?.scrollIntoView({ behavior: 'smooth', block: 'start' }))
  }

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
        <select aria-label="Water body" value={siteFilter} onChange={(event) => setParam('site', event.target.value)} className="ml-auto h-9 rounded-lg border border-slate-200 bg-white px-2.5 text-xs font-medium text-slate-700 outline-none focus:border-brand-400">
          <option value="all">All water bodies</option>
          {sites.map((site) => <option key={site.id} value={site.id}>{site.name}</option>)}
        </select>
      </div>

      <div className="grid items-start gap-5 xl:grid-cols-[minmax(0,1fr)_minmax(400px,0.85fr)]">
        <section aria-label="Reports" className="overflow-hidden rounded-xl border border-slate-200 bg-white shadow-card">
          {visible.length ? (
            <div className="divide-y divide-slate-100">
              {visible.map((report) => <ReportCard key={report.id} report={report} siteName={siteOf(report)?.name} active={report.id === selected?.id} onSelect={openReport} />)}
            </div>
          ) : (
            <p className="px-5 py-12 text-center text-xs text-slate-500">{statusFilter === 'review' ? 'Nothing to review right now.' : 'No reports here.'}</p>
          )}
        </section>

        <section id="report-side" aria-label="Report" className="flex scroll-mt-20 flex-col overflow-hidden rounded-xl border border-slate-200 bg-white shadow-card xl:sticky xl:top-20 xl:max-h-[calc(100svh-10rem)]">
          {selected ? (
            // Keyed by report, so a newly opened report starts at the top with an empty review.
            <div key={selected.id} className="min-h-0 flex-1 overflow-y-auto p-5">
              <ReportDetail report={selected} siteName={selectedSite?.name} showPrivate>
                {selectedSite && canCompare && <Button type="button" variant="secondary" onClick={() => setComparingId(selectedSite.id)} className="mt-5 h-10 w-full">View satellite comparison</Button>}
                {canReview && (
                  <div className="mt-5 border-t border-slate-100 pt-5">
                    <ReportReview report={selected} site={selectedSite} onDone={reviewed} />
                  </div>
                )}
              </ReportDetail>
            </div>
          ) : (
            <p className="py-10 text-center text-xs text-slate-500">Select a report to see it here.</p>
          )}
        </section>
      </div>

      {comparing && <ComparisonModal site={comparing} onClose={closeComparison} />}
      <Toast message={notice} />
    </div>
  )
}
