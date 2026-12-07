import { Camera } from 'lucide-react'
import { Link, useSearchParams } from 'react-router-dom'
import { MonitoringExplorer } from '../components/map/MonitoringExplorer'
import { Button } from '../components/ui/Button'
import { useApp } from '../hooks/useApp'

export function ExplorePage() {
  const { sites, communityReports, myReportIds } = useApp()
  const [searchParams] = useSearchParams()
  const reportId = searchParams.get('report')
  const siteId = searchParams.get('site')

  const mine = communityReports.filter((report) => myReportIds.includes(report.id))

  return (
    <div className="animate-fade-in space-y-3">
      <header className="flex flex-wrap items-end justify-between gap-3">
        <div className="min-w-0">
          <h1 className="text-xl font-bold tracking-tight text-slate-950">Lakes and ponds we watch</h1>
          <p className="mt-1 text-xs leading-5 text-slate-500">Tap a lake to see how it is doing.</p>
        </div>
        <div className="flex flex-wrap items-center gap-2">
          {mine.length > 0 && <Link to="/my-reports" className="rounded-lg border border-slate-200 bg-white px-3 py-2 text-xs font-semibold text-slate-700 shadow-card transition hover:bg-slate-50">My reports ({mine.length})</Link>}
          <Button as={Link} to="/report"><Camera size={16} />Report a problem</Button>
        </div>
      </header>

      <MonitoringExplorer key={`${siteId}-${reportId}`} sites={sites} reports={communityReports} publicView initialSiteId={siteId} initialReportId={reportId} mineIds={myReportIds} />
    </div>
  )
}
