import { ArrowLeft, Download, LoaderCircle, MapPin } from 'lucide-react'
import { Link, useNavigate, useParams, useSearchParams } from 'react-router-dom'
import { SatelliteComparison } from '@/features/compare/components/SatelliteComparison'
import { Badge } from '@/shared/components/Badge'
import { Button } from '@/shared/components/Button'
import { SITE_STATUS } from '@/domain/status'
import { useApp } from '@/store/useApp'
import { DEFAULT_DATES, SCENE_WINDOWS, useComparison } from '@/features/compare/hooks/useComparison'

const inputClass = 'mt-1.5 block h-10 w-full rounded-lg border border-slate-200 bg-white px-3 text-sm text-slate-800 outline-none focus:border-brand-400 focus:ring-2 focus:ring-brand-100'

export function ComparePage() {
  const { siteId } = useParams()
  const { sites } = useApp()
  const navigate = useNavigate()
  const [searchParams, setSearchParams] = useSearchParams()
  const site = sites.find((item) => item.id === siteId)
  const windowParam = Number(searchParams.get('w'))
  const dates = {
    from: searchParams.get('from') ?? DEFAULT_DATES.from,
    to: searchParams.get('to') ?? DEFAULT_DATES.to,
    windowDays: SCENE_WINDOWS.includes(windowParam) ? windowParam : DEFAULT_DATES.windowDays,
  }
  const comparison = useComparison(site, dates)
  const { result, siteReport } = comparison

  if (!site) {
    return (
      <div className="grid min-h-[60vh] place-items-center text-center"><div><MapPin size={28} className="mx-auto text-slate-500" /><h2 className="mt-4 text-xl font-semibold text-slate-900">Water body not found</h2><Button as={Link} to="/sites" className="mt-5"><ArrowLeft size={15} />Back to sites</Button></div></div>
    )
  }

  const status = SITE_STATUS[site.status]

  return (
    <div className="animate-fade-in space-y-6 pb-8">
      <header className="flex flex-col justify-between gap-4 lg:flex-row lg:items-end">
        <div>
          <Link to={`/sites/${site.id}`} className="inline-flex items-center gap-1.5 text-xs font-semibold text-slate-500 hover:text-slate-900"><ArrowLeft size={14} />Back to {site.name}</Link>
          <div className="mt-3 flex flex-wrap items-center gap-2"><h2 className="text-2xl font-bold tracking-tight text-slate-950 sm:text-3xl">{site.name}</h2><Badge tone={status.tone}>{status.label}</Badge></div>
          <p className="mt-2 flex items-center gap-1.5 text-sm text-slate-500"><MapPin size={15} />{site.location} · {site.area} mapped</p>
        </div>
        <div className="flex flex-col gap-3 sm:flex-row sm:items-end">
        {result && (
          <Button type="button" variant="secondary" onClick={siteReport.downloadPdf} disabled={siteReport.pdf.busy} className="h-10">
            {siteReport.pdf.busy ? <LoaderCircle size={15} className="animate-spin" /> : <Download size={15} />}Site report PDF
          </Button>
        )}
        <label className="block">
          <span className="text-xs font-semibold text-slate-600">Water body</span>
          <select value={site.id} onChange={(event) => navigate(`/compare/${event.target.value}?${searchParams.toString()}`)} className={`${inputClass} lg:w-64`}>
            {sites.map((item) => <option key={item.id} value={item.id}>{item.name}</option>)}
          </select>
        </label>
        </div>
      </header>

      <SatelliteComparison
        site={site}
        comparison={comparison}
        dates={dates}
        onDatesChange={(next) => setSearchParams({ from: next.from, to: next.to, w: String(next.windowDays) }, { replace: true })}
      />
    </div>
  )
}
