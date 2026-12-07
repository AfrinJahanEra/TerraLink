import { ArrowLeft, Camera, MapPin } from 'lucide-react'
import { useMemo, useState } from 'react'
import { Link, useParams } from 'react-router-dom'
import { PublicReportCard, PublicReportDetail } from '../components/community/PublicReport'
import { WetlandMap } from '../components/map/WetlandMap'
import { Badge } from '../components/ui/Badge'
import { Button } from '../components/ui/Button'
import { SITE_GROUP, siteGroup } from '../constants/status'
import { useApp } from '../hooks/useApp'

/** A saved satellite measurement, said in one plain sentence. Unreliable measurements are left out. */
const MEASURED_TEXT = {
  decrease: 'Satellite images show the water area has become smaller.',
  increase: 'Satellite images show the water area has grown.',
  within_uncertainty: 'Satellite images show no clear change in the water area.',
}

export function PublicPondPage() {
  const { siteId } = useParams()
  const { sites, communityReports } = useApp()
  const [reportId, setReportId] = useState(null)
  const site = sites.find((item) => item.id === siteId)
  const siteList = useMemo(() => (site ? [site] : []), [site])

  if (!site) {
    return (
      <div className="grid min-h-[50vh] place-items-center text-center">
        <div><MapPin size={28} className="mx-auto text-slate-500" /><h1 className="mt-4 text-lg font-semibold text-slate-900">Lake not found</h1><p className="mt-2 text-sm text-slate-500">This is not one of the lakes and ponds we watch.</p><Button as={Link} to="/explore" className="mt-5"><ArrowLeft size={15} />Back to the map</Button></div>
      </div>
    )
  }

  const group = SITE_GROUP[siteGroup(site.status)]
  const measured = site.measured ? MEASURED_TEXT[site.measured.result.verdict] : null
  const reports = communityReports.filter((report) => report.siteId === site.id && report.status !== 'rejected').sort((a, b) => b.createdAt.localeCompare(a.createdAt))
  const selected = reports.find((report) => report.id === reportId) ?? null
  const reportTarget = `/report?site=${site.id}`

  return (
    <div className="animate-fade-in space-y-3">
      <header className="flex flex-wrap items-end justify-between gap-3">
        <div className="min-w-0 max-w-2xl">
          <Link to="/explore" className="inline-flex items-center gap-1.5 text-xs font-semibold text-slate-500 hover:text-slate-900"><ArrowLeft size={13} />Back to the map</Link>
          <div className="mt-1 flex flex-wrap items-center gap-2.5"><h1 className="text-xl font-bold tracking-tight text-slate-950">{site.name}</h1><Badge tone={group.tone}>{group.label}</Badge></div>
          <p className="mt-0.5 flex items-center gap-1.5 text-xs text-slate-500"><MapPin size={13} />{site.location}</p>
          <p className="mt-2 text-sm leading-6 text-slate-700">{group.meaning}{measured ? ` ${measured}` : ''}</p>
        </div>
        <Button as={Link} to={reportTarget}><Camera size={16} />Report a problem here</Button>
      </header>

      <div className="grid grid-cols-1 items-start gap-3 xl:grid-cols-[minmax(0,1.55fr)_minmax(340px,1fr)]">
        <div className="overflow-hidden rounded-xl border border-slate-200 bg-white shadow-card">
          <WetlandMap sites={siteList} reports={reports} selectedSite={site} selectedReportId={selected?.id} onSelectSite={() => {}} onSelectReport={setReportId} simple className="h-[420px]" />
        </div>

        <section aria-labelledby="pond-reports" className="overflow-hidden rounded-xl border border-slate-200 bg-white shadow-card">
          <h2 id="pond-reports" className="border-b border-slate-100 px-4 py-3 text-[13px] font-semibold text-slate-900">Problems reported here{reports.length ? ` (${reports.length})` : ''}</h2>
          {reports.length ? (
            <div className="max-h-[360px] divide-y divide-slate-100 overflow-y-auto">{reports.map((report) => <PublicReportCard key={report.id} report={report} siteName={site.name} active={report.id === reportId} onSelect={setReportId} />)}</div>
          ) : (
            <div className="px-5 py-10 text-center">
              <p className="text-xs font-semibold text-slate-700">No problems reported here yet</p>
              <p className="mt-1 text-[11px] text-slate-500">Seen something wrong? <Link to={reportTarget} className="font-semibold text-brand-700 hover:text-brand-900">Report it</Link>.</p>
            </div>
          )}
          {selected && <div className="border-t border-slate-100 p-4"><PublicReportDetail report={selected} siteName={site.name} /></div>}
        </section>
      </div>
    </div>
  )
}
