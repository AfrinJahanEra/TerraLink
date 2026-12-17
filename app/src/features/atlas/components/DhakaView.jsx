import 'leaflet/dist/leaflet.css'
import { useEffect, useMemo, useState } from 'react'
import { CircleMarker, ImageOverlay, MapContainer, Polygon, TileLayer, Tooltip, useMap } from 'react-leaflet'
import { CapsuleSwitch } from '@/shared/components/CapsuleTabs'
import { ESRI_ATTRIBUTION, ESRI_TILES } from '@/shared/services/aerial'
import { cn } from '@/shared/utils/cn'
import { dashboardSites } from '@/data/pilotSites'
import { REPORT_CATEGORIES, publicReportStatus } from '@/domain/reports'
import { ATLAS_SOURCES, districtChartRows, formatKm2, lakeIsReliable, latestMeasured, reportsUpTo, stepFigures, timelineSteps, yearOnYear } from '@/domain/atlas'
import { ATLAS_BASE, useLazyAtlasFile } from '../useAtlasData'
import { WaterYearsChart } from './AtlasCharts'
import { LakePanel } from './LakePanel'
import { Timeline } from './Timeline'

const card = 'rounded-2xl border border-slate-200 bg-white shadow-card'
const VERDICT_COLOR = { decrease: '#f97316', increase: '#22d3ee', within_uncertainty: '#ffffff' }
const STATUS_COLOR = { Waiting: '#94a3b8', 'Being checked': '#46b2b2', Confirmed: '#facc15', Fixed: '#22c55e', 'Not confirmed': '#64748b' }
const FINDING_COLOR = { floating_vegetation: '#84cc16', debris: '#f59e0b' }

/** Fits the map to the city, or to the picked lake. */
function Framer({ bounds }) {
  const map = useMap()
  useEffect(() => { map.fitBounds(bounds, { padding: [16, 16], animate: true }) }, [map, bounds])
  return null
}

function Sparkline({ lake }) {
  const values = lake.months.map((record) => (record.status === 'measured' && record.quality === 'suitable' ? record.waterHa : null))
  const known = values.filter((value) => value !== null)
  if (known.length < 2) return null
  const min = Math.min(...known)
  const max = Math.max(...known)
  const points = values.map((value, index) => (value === null ? null : `${(index / (values.length - 1)) * 100},${max === min ? 10 : 18 - ((value - min) / (max - min)) * 16}`)).filter(Boolean)
  return <svg viewBox="0 0 100 20" preserveAspectRatio="none" aria-hidden="true" className="h-6 w-full"><polyline points={points.join(' ')} fill="none" stroke="#2563eb" strokeWidth="1.2" vectorEffect="non-scaling-stroke" /></svg>
}

/** Dhaka: the city's water year by year over satellite imagery, its lakes month by month, and residents' reports. */
export function DhakaView({ dhaka, lakes, reports }) {
  const years = dhaka?.years ?? null
  const [source, setSource] = useState('jrc')
  const [layer, setLayer] = useState(dhaka?.frames ? 'water' : 'none')
  const [stepId, setStepId] = useState(years ? String(years.jrc.at(-1)) : '')
  const [lakeId, setLakeId] = useState(null)
  const [lakeMonth, setLakeMonth] = useState(null)

  const sites = useMemo(() => Object.fromEntries(dashboardSites.map((site) => [site.id, site])), [])
  const steps = useMemo(() => (years ? timelineSteps(years[source], false) : []), [years, source])
  const step = steps.find((item) => item.id === stepId) ?? steps.at(-1) ?? null
  const [west, south, east, north] = dhaka?.box ?? [90.30, 23.65, 90.53, 23.90]
  const cityBounds = useMemo(() => [[south, west], [north, east]], [south, west, north, east])
  const lake = lakeId ? lakes?.lakes?.[lakeId] : null
  const lakeSite = lakeId ? sites[lakeId] : null
  const lakeBounds = useMemo(() => (lakeSite ? [[lakeSite.imageBox[1], lakeSite.imageBox[0]], [lakeSite.imageBox[3], lakeSite.imageBox[2]]] : null), [lakeSite])
  const findingsFile = useLazyAtlasFile(lake?.measurable ? `lakes/${lakeId}.json` : null)
  const monthIndex = lake?.measurable ? Math.max(0, lakes.months.indexOf(lakeMonth)) : -1
  const findings = lake?.measurable ? findingsFile.data?.months?.[lakes.months[monthIndex]] ?? [] : []

  // Every frame of the record is fetched ahead, so playing through the years does not flicker.
  useEffect(() => {
    if (!years || !dhaka?.frames) return
    for (const year of years[source]) new Image().src = `${ATLAS_BASE}dhaka/${source}-${year}.png`
  }, [years, source, dhaka])

  function changeSource(next) {
    const year = step && years[next].includes(step.year) ? step.year : (step?.year ?? 0) < years[next][0] ? years[next][0] : years[next].at(-1)
    setSource(next)
    setStepId(String(year))
  }
  function pickLake(id) {
    setLakeId(id)
    const picked = lakes?.lakes?.[id]
    if (picked?.measurable) setLakeMonth(lakes.months[latestMeasured(picked)] ?? lakes.months.at(-1))
  }

  const overlay = layer === 'water' && step ? `${ATLAS_BASE}dhaka/${source}-${step.year}.png` : layer === 'change' ? `${ATLAS_BASE}${dhaka.frames.change}` : null
  const shownReports = reportsUpTo(reports.filter((report) => Number.isFinite(report.latitude) && Number.isFinite(report.longitude)), step ?? { year: 9999, month: null })
  const city = years && step ? stepFigures(dhaka.stats[source], null, step, dhaka.areaKm2 ?? Infinity) : null
  const chartRows = useMemo(() => (years ? districtChartRows({ years, districts: { city: dhaka.stats } }, 'city', dhaka.areaKm2) : []), [years, dhaka])
  const legend = layer === 'change' ? dhaka.classes.change.map((name, index) => [dhaka.classes.changeColors[index], name]) : layer === 'water' ? dhaka.classes.frame.map((name, index) => [dhaka.classes.frameColors[index], name]) : []

  return (
    <div className="space-y-4">
      <div className="grid grid-cols-[minmax(0,1fr)] gap-4 lg:grid-cols-[minmax(0,1.45fr)_minmax(300px,1fr)]">
        <section aria-label="Dhaka map" className={cn(card, 'overflow-hidden')}>
          <div className="flex flex-wrap items-center justify-between gap-2 p-3 sm:p-4">
            {years ? (
              <CapsuleSwitch label="Satellite record" size="sm" value={source} onChange={changeSource} options={[
                { id: 'jrc', label: `Landsat ${years.jrc[0]}–${years.jrc.at(-1)}` },
                { id: 'dw', label: `Sentinel-2 ${years.dw[0]}–${years.dw.at(-1)}` },
              ]} />
            ) : <p className="text-xs text-slate-500">The city&apos;s yearly water maps are not built yet.</p>}
            <CapsuleSwitch label="Map layer" size="sm" value={layer} onChange={setLayer} options={[
              ...(dhaka?.frames ? [{ id: 'water', label: 'Water that year' }, { id: 'change', label: 'Change 1984–2021' }] : []),
              { id: 'none', label: 'Imagery only' },
            ]} />
          </div>
          {years && layer === 'water' && <div className="px-3 pb-3 sm:px-4"><Timeline steps={steps} value={step.id} onChange={setStepId} label="Year" speed={700} className="shadow-none" /></div>}
          <div className="relative isolate h-[420px] sm:h-[520px]">
            <MapContainer bounds={cityBounds} maxZoom={18} zoomSnap={0.25} scrollWheelZoom={false} className="absolute inset-0 z-0 size-full bg-slate-900" aria-label="Map of Dhaka's water">
              <Framer bounds={lakeBounds ?? cityBounds} />
              <TileLayer url={ESRI_TILES} attribution={ESRI_ATTRIBUTION} maxNativeZoom={19} maxZoom={18} opacity={0.75} />
              {overlay && <ImageOverlay key={overlay} url={overlay} bounds={cityBounds} opacity={0.82} />}
              {dashboardSites.map((site) => {
                const record = lakes?.lakes?.[site.id]
                const trend = lakeIsReliable(record) ? yearOnYear(record, latestMeasured(record, true)) : null
                const picked = site.id === lakeId
                return (
                  <Polygon key={site.id} positions={[site.boundary, ...site.boundaryHoles]} eventHandlers={{ click: () => pickLake(site.id) }}
                    pathOptions={{ color: picked ? '#facc15' : VERDICT_COLOR[trend?.verdict] ?? '#e2e8f0', weight: picked ? 3 : 2, fillOpacity: 0.05, dashArray: picked ? null : '5 4' }}>
                    <Tooltip sticky>{site.name}</Tooltip>
                  </Polygon>
                )
              })}
              {findings.map((finding, index) => (
                <Polygon key={`${finding.c}-${index}`} positions={finding.g.map((ring) => ring.map(([lon, lat]) => [lat, lon]))} pathOptions={{ color: FINDING_COLOR[finding.c], weight: 1.5, fillOpacity: 0.55 }}>
                  <Tooltip>{finding.c === 'debris' ? 'Possible debris' : 'Floating plants'} · {Math.round(finding.areaM2).toLocaleString('en-US')} m²</Tooltip>
                </Polygon>
              ))}
              {shownReports.map((report) => {
                const status = publicReportStatus(report)
                return (
                  <CircleMarker key={report.id} center={[report.latitude, report.longitude]} radius={6} pathOptions={{ color: '#0f172a', weight: 1.5, fillColor: STATUS_COLOR[status?.label] ?? '#94a3b8', fillOpacity: 0.95 }}>
                    <Tooltip>{REPORT_CATEGORIES[report.category]?.label ?? 'Report'} · {String(report.observedAt).slice(0, 10)} · {status?.label}</Tooltip>
                  </CircleMarker>
                )
              })}
            </MapContainer>
          </div>
          <div className="flex flex-wrap items-center gap-x-4 gap-y-1 px-3 py-2.5 text-[11px] text-slate-500 sm:px-4">
            {legend.map(([color, name]) => <span key={name} className="inline-flex items-center gap-1.5"><span className="size-2.5 rounded-sm" style={{ background: color }} />{name}</span>)}
            <span className="inline-flex items-center gap-1.5"><span className="size-2.5 rounded-full border border-slate-900 bg-amber-300" />Resident report</span>
            {lake?.measurable && <span className="inline-flex items-center gap-1.5"><span className="size-2.5 rounded-sm bg-lime-500" />Floating plants<span className="ml-2 size-2.5 rounded-sm bg-amber-500" />Possible debris</span>}
          </div>
        </section>

        <div className="min-w-0 space-y-4">
          {years && (
            <section aria-label="Dhaka's water" className={cn(card, 'p-4 sm:p-5')}>
              <h3 className="text-sm font-semibold text-slate-900">Water in central Dhaka</h3>
              <p className="mt-0.5 text-[11px] text-slate-500">The map&apos;s box, about {Math.round((east - west) * 102)} × {Math.round((north - south) * 111)} km · {ATLAS_SOURCES[source].long}</p>
              <p className="mt-3 text-3xl font-black tabular-nums tracking-tight text-slate-950">{city?.water === undefined ? '—' : formatKm2(city.water)}</p>
              <p className="text-[11px] text-slate-500">in {step.label}{city?.permanent !== null && city?.permanent !== undefined ? `, ${formatKm2(city.permanent)} of it all year` : ''}</p>
              <div className="mt-3"><WaterYearsChart rows={chartRows} year={step.year} height={170} /></div>
            </section>
          )}

          <section aria-label="Lakes" className={cn(card, 'p-4 sm:p-5')}>
            <h3 className="text-sm font-semibold text-slate-900">Lakes in Dhaka</h3>
            <p className="mt-0.5 text-[11px] text-slate-500">Measured every month from Sentinel-2. Pick one to follow it month by month.</p>
            {!lakes && <p className="mt-3 text-xs text-slate-500">The lake history is not built yet.</p>}
            <ul className="mt-3 space-y-2">
              {lakes && dashboardSites.map((site) => {
                const record = lakes.lakes[site.id]
                if (!record) return null
                const reliable = lakeIsReliable(record)
                const latest = reliable ? latestMeasured(record, true) : -1
                const now = latest >= 0 ? record.months[latest] : null
                const trend = latest >= 0 ? yearOnYear(record, latest) : null
                return (
                  <li key={site.id}>
                    <button type="button" onClick={() => pickLake(site.id)} aria-pressed={site.id === lakeId} className={cn('w-full rounded-xl border px-3 py-2.5 text-left transition', site.id === lakeId ? 'border-brand-600 bg-brand-50/60' : 'border-slate-200 hover:bg-slate-50')}>
                      <span className="flex items-baseline justify-between gap-2">
                        <span className="truncate text-xs font-semibold text-slate-900">{site.name}</span>
                        <span className="shrink-0 text-xs font-bold tabular-nums text-slate-900">{now ? `${now.waterHa.toFixed(1)} ha` : '—'}</span>
                      </span>
                      {reliable ? <Sparkline lake={record} /> : null}
                      <span className="block text-[10px] text-slate-500">
                        {!record.measurable ? 'Under 1 ha: too small for 10 m pixels, so only ground reports count.'
                          : !reliable ? 'The satellite cannot tell its water from the banks, so only ground reports count.'
                            : now ? `${now.date} · ${trend ? { decrease: 'less water than a year before', increase: 'more water than a year before', within_uncertainty: 'no measurable change in a year' }[trend.verdict] : 'not comparable with a year before'}` : 'No clear month yet'}
                      </span>
                    </button>
                  </li>
                )
              })}
            </ul>
          </section>
        </div>
      </div>

      {lake && <LakePanel lake={lake} site={lakeSite} months={lakes.months} month={lakes.months[monthIndex] ?? null} onMonth={setLakeMonth} findings={findings} findingsLoading={findingsFile.loading} reports={reports.filter((report) => report.siteId === lakeId)} onClose={() => setLakeId(null)} />}
    </div>
  )
}
