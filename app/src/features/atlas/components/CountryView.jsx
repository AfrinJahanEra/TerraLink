import { LoaderCircle } from 'lucide-react'
import { useMemo, useState } from 'react'
import { CapsuleSwitch } from '@/shared/components/CapsuleTabs'
import { cn } from '@/shared/utils/cn'
import {
  ATLAS_SOURCES, METRICS, NO_DATA_COLOR, binCounts, binIndex, binLabels, colorFor, districtChartRows, formatKm2, formatValue,
  metricFor, metricValue, nationalFigures, stepFigures, timelineSteps, topLosses,
} from '@/domain/atlas'
import { useLazyAtlasFile } from '../useAtlasData'
import { WaterYearsChart } from './AtlasCharts'
import { DistrictMap } from './DistrictMap'
import { Timeline } from './Timeline'

const card = 'rounded-2xl border border-slate-200 bg-white shadow-card'

function Legend({ metric, help, counts, missing }) {
  const labels = binLabels(metric)
  return (
    <div>
      <p className="text-[11px] font-semibold text-slate-700">{metric.label}<span className="font-normal text-slate-400"> · {help}</span></p>
      <ol className="mt-2 grid grid-cols-3 gap-x-1.5 gap-y-2 sm:grid-cols-5">
        {metric.colors.map((color, index) => (
          <li key={color}>
            <span className="block h-2.5 rounded-full" style={{ background: color }} />
            <span className="mt-1 block text-[10px] font-semibold leading-3 text-slate-700">{labels[index]}</span>
            <span className="block text-[10px] text-slate-400">{counts[index]} {counts[index] === 1 ? 'district' : 'districts'}</span>
          </li>
        ))}
      </ol>
      {missing > 0 && (
        <p className="mt-1.5 flex items-center gap-1.5 text-[10px] text-slate-500">
          <span className="inline-block size-2.5 rounded-sm" style={{ background: NO_DATA_COLOR }} />
          {missing} {missing === 1 ? 'district' : 'districts'} with too little clear data at this time
        </p>
      )}
    </div>
  )
}

function Figure({ label, value, detail }) {
  return (
    <div>
      <dt className="text-[11px] text-slate-500">{label}</dt>
      <dd className="mt-0.5 text-base font-bold tabular-nums tracking-tight text-slate-950">{value}</dd>
      {detail && <dd className="text-[10px] text-slate-400">{detail}</dd>}
    </div>
  )
}

/** Bangladesh district by district: a coloured map for the step on the timeline, and the picked district's history. */
export function CountryView({ districts, country }) {
  const features = districts.features
  const [source, setSource] = useState('jrc')
  const [monthly, setMonthly] = useState(false)
  const [metricId, setMetricId] = useState('water')
  const [stepId, setStepId] = useState(String(country.years.jrc.at(-1)))
  const [selectedId, setSelectedId] = useState('dhaka')
  const monthlyFile = useLazyAtlasFile(monthly ? 'country-monthly.json' : null)

  const years = country.years[source]
  const steps = useMemo(() => timelineSteps(years, monthly), [years, monthly])
  const step = steps.find((item) => item.id === stepId) ?? steps.at(-1)
  // Permanent water is a yearly class; a month only has water or not.
  const metric = metricFor(monthly && metricId === 'permanent' ? 'water' : metricId, source)
  const monthlyData = monthly ? monthlyFile.data : null
  const waiting = monthly && monthlyFile.loading

  /** Keep the same year (and month) when the record changes, or the nearest year it has. */
  function changeSource(next) {
    const nextYears = country.years[next]
    const year = nextYears.includes(step.year) ? step.year : step.year < nextYears[0] ? nextYears[0] : nextYears.at(-1)
    setSource(next)
    setStepId(step.month === null ? String(year) : `${year}-${String(step.month + 1).padStart(2, '0')}`)
  }
  function changeMonthly(next) {
    setMonthly(next)
    setStepId(next ? `${step.year}-01` : String(step.year))
  }

  const values = useMemo(() => {
    if (waiting) return {}
    return Object.fromEntries(features.map((feature) => [feature.properties.id, metricValue(metric.id, {
      district: feature.properties, country, monthly: monthlyData, source, step,
    })]))
  }, [country, features, metric.id, monthlyData, source, step, waiting])

  const { counts, missing } = binCounts(metric, Object.values(values))
  const paint = (id) => {
    const value = values[id]
    const long = formatValue(metric, value)
    return {
      fill: waiting ? NO_DATA_COLOR : colorFor(metric, value),
      text: value === null || value === undefined ? '—' : long,
      long,
      dark: value !== null && value !== undefined && binIndex(value, metric.thresholds) >= 3,
    }
  }

  const national = waiting ? null : nationalFigures(country, monthlyData, features.map((f) => f.properties), source, step)
  const selected = features.find((feature) => feature.properties.id === selectedId)?.properties
  const selectedData = country.districts[selectedId]
  const figures = selected && !waiting ? stepFigures(selectedData[source], monthlyData?.districts?.[selectedId]?.[source], step, selected.areaKm2) : null
  // The React Compiler memoizes this by what it reads, so no useMemo is needed.
  const chartRows = districtChartRows(country, selectedId, selected?.areaKm2)
  const losses = useMemo(() => topLosses(country, features.map((f) => f.properties)), [country, features])
  const sorted = useMemo(() => [...features].sort((a, b) => a.properties.name.localeCompare(b.properties.name)), [features])

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-end justify-between gap-4">
        <div>
          <p className="text-4xl font-black tabular-nums tracking-tight text-slate-950 sm:text-5xl">{national ? formatKm2(national.water).replace(' km²', '') : '…'}<span className="ml-1.5 text-lg font-bold text-slate-500 sm:text-xl">km²</span></p>
          <p className="mt-1 text-sm font-medium text-slate-600">of water in Bangladesh&apos;s districts, {step.label} <span className="text-slate-400">· {ATLAS_SOURCES[source].long}</span></p>
          {national?.unseen > 0 && <p className="mt-0.5 text-[11px] text-slate-500">Not counted: {national.unseen} {national.unseen === 1 ? 'district' : 'districts'} with too little clear data.</p>}
        </div>
        <div className="flex flex-wrap gap-2">
          <CapsuleSwitch label="Satellite record" size="sm" value={source} onChange={changeSource} options={[
            { id: 'jrc', label: `Landsat ${country.years.jrc[0]}–${country.years.jrc.at(-1)}` },
            { id: 'dw', label: `Sentinel-2 ${country.years.dw[0]}–${country.years.dw.at(-1)}` },
          ]} />
          <CapsuleSwitch label="Step" size="sm" value={monthly ? 'month' : 'year'} onChange={(id) => changeMonthly(id === 'month')} options={[{ id: 'year', label: 'Years' }, { id: 'month', label: 'Months' }]} />
        </div>
      </div>

      <Timeline steps={steps} value={step.id} onChange={setStepId} label={monthly ? 'Month' : 'Year'} speed={monthly ? 380 : 650} />

      <div className="grid grid-cols-[minmax(0,1fr)] gap-4 lg:grid-cols-[minmax(0,1.45fr)_minmax(300px,1fr)]">
        <section aria-label="District map" className={cn(card, 'p-4 sm:p-5')}>
          <div className="flex flex-wrap items-start justify-between gap-3">
            <CapsuleSwitch label="What the colours show" size="sm" value={metric.id} onChange={setMetricId} options={Object.values(METRICS).filter((item) => !(monthly && item.id === 'permanent')).map((item) => ({ id: item.id, label: item.label }))} />
            {waiting && <span className="inline-flex items-center gap-1.5 text-xs text-slate-500"><LoaderCircle size={14} className="animate-spin" />Loading months</span>}
          </div>
          <div className="mt-4"><Legend metric={metric} help={monthly && metric.helpMonth ? metric.helpMonth : metric.help} counts={counts} missing={waiting ? 0 : missing} /></div>
          {monthly && !waiting && !monthlyData && <p className="mt-3 rounded-lg bg-amber-50 px-3 py-2 text-xs text-amber-800">The monthly figures are not built yet.</p>}
          <div className="mx-auto mt-3 max-w-[620px]">
            <DistrictMap features={features} paint={paint} selectedId={selectedId} onSelect={setSelectedId} ariaLabel={`Map of Bangladesh's 64 districts coloured by ${metric.label.toLowerCase()}, ${step.label}`} />
          </div>
        </section>

        <div className="min-w-0 space-y-4">
          <section aria-label="District" className={cn(card, 'p-4 sm:p-5')}>
            <label className="block">
              <span className="sr-only">District</span>
              <select value={selectedId} onChange={(event) => setSelectedId(event.target.value)} className="h-10 w-full rounded-lg border border-slate-200 bg-white px-3 text-base font-semibold text-slate-900 outline-none focus:border-brand-400 sm:text-sm">
                {sorted.map((feature) => <option key={feature.properties.id} value={feature.properties.id}>{feature.properties.name}</option>)}
              </select>
            </label>
            {selected && (
              <>
                <p className="mt-2 text-[11px] text-slate-500">{selected.areaKm2.toLocaleString('en-US')} km² · {step.label} · {ATLAS_SOURCES[source].label}</p>
                <dl className="mt-3 grid grid-cols-3 gap-3">
                  <Figure label="Water" value={figures?.seen ? formatKm2(figures.water) : '—'} detail={figures?.seen ? `${((figures.water / selected.areaKm2) * 100).toFixed(1)}% of the district` : 'Too little clear data'} />
                  {figures?.permanent !== null && figures?.permanent !== undefined
                    ? <Figure label="Permanent" value={figures.seen ? formatKm2(figures.permanent) : '—'} detail="all year" />
                    : <Figure label="Unseen" value={figures ? formatKm2(figures.noData) : '—'} detail="cloud or no image" />}
                  <Figure label="Lost since 1984" value={formatKm2(selectedData.change.lost)} detail={`gained ${formatKm2(selectedData.change.gained)}`} />
                </dl>
                <div className="mt-4">
                  <WaterYearsChart rows={chartRows} year={step.year} />
                </div>
              </>
            )}
          </section>

          <section aria-label="Most water lost" className={cn(card, 'p-4 sm:p-5')}>
            <h3 className="text-sm font-semibold text-slate-900">Most water lost, 1984 to 2021</h3>
            <p className="mt-0.5 text-[11px] text-slate-500">Water in 1984 that was land by 2021 (Landsat, JRC).</p>
            <ol className="mt-3 space-y-1.5">
              {losses.map(({ district, lost }) => (
                <li key={district.id}>
                  <button type="button" onClick={() => setSelectedId(district.id)} className={cn('group flex w-full items-center gap-2 rounded-lg px-1.5 py-1 text-left text-xs transition hover:bg-slate-50', district.id === selectedId && 'bg-slate-50')}>
                    <span className="w-24 shrink-0 truncate font-medium text-slate-700">{district.name}</span>
                    <span className="h-2 flex-1 overflow-hidden rounded-full bg-slate-100"><span className="block h-full rounded-full bg-orange-500" style={{ width: `${(lost / losses[0].lost) * 100}%` }} /></span>
                    <span className="w-16 shrink-0 text-right font-semibold tabular-nums text-slate-900">{formatKm2(lost)}</span>
                  </button>
                </li>
              ))}
            </ol>
          </section>
        </div>
      </div>
    </div>
  )
}
