import { TriangleAlert, X } from 'lucide-react'
import { useMemo, useState } from 'react'
import { Badge } from '@/shared/components/Badge'
import { REPORT_CATEGORIES, publicReportStatus } from '@/domain/reports'
import { lakeChartRows, lakeIsReliable, monthLabel, yearOnYear } from '@/domain/atlas'
import { LakeMonthsChart } from './AtlasCharts'
import { Timeline } from './Timeline'

/** Why a month is of limited quality, in the app's own terms: part of the lake unseen, or two water estimates disagree. */
function qualityNote(record) {
  if (record.quality === 'suitable') return ['emerald', 'Full quality']
  const reasons = [record.validPct < 90 && 'part of the lake under cloud', record.agreement < 0.75 && 'two water estimates disagree'].filter(Boolean)
  return ['amber', `Limited quality${reasons.length ? `: ${reasons.join(', ')}` : ''}`]
}
const VERDICT = {
  decrease: 'Less water than a year before, by more than the measurement error.',
  increase: 'More water than a year before, by more than the measurement error.',
  within_uncertainty: 'No measurable change from a year before: the difference is within the measurement error.',
}

const patches = (count) => `${count} ${count === 1 ? 'patch' : 'patches'}`

function Figure({ label, value, detail }) {
  return (
    <div className="rounded-xl bg-slate-50 px-3 py-2.5">
      <dt className="text-[11px] text-slate-500">{label}</dt>
      <dd className="mt-0.5 text-lg font-bold tabular-nums tracking-tight text-slate-950">{value}</dd>
      {detail && <dd className="text-[10px] leading-4 text-slate-500">{detail}</dd>}
    </div>
  )
}

/** One lake month by month: water, floating plants and debris, and what residents reported. */
export function LakePanel({ lake, site, months, month, onMonth, findings, findingsLoading, reports, onClose }) {
  const [showRaw, setShowRaw] = useState(false)
  const reliable = lakeIsReliable(lake)
  const steps = useMemo(() => months.map((m) => ({ id: m, label: monthLabel(m) })), [months])
  const rows = useMemo(() => (lake.measurable ? lakeChartRows(lake) : []), [lake])
  const index = month ? months.indexOf(month) : -1
  const record = index >= 0 && lake.measurable ? lake.months[index] : null
  const trend = record ? yearOnYear(lake, index) : null
  const waste = record?.status === 'measured' && record.waste?.debris !== undefined ? record.waste : null
  const counts = { floating_vegetation: 0, debris: 0 }
  for (const finding of findings) counts[finding.c] += 1
  const upTo = month ? `${month}-31` : '9999'
  const lakeReports = reports.filter((report) => report.status !== 'rejected' && String(report.observedAt).slice(0, 10) <= upTo)
    .sort((a, b) => String(b.observedAt).localeCompare(String(a.observedAt)))

  return (
    <section aria-label={site?.name ?? lake.name} className="rounded-2xl border border-slate-200 bg-white p-4 shadow-card sm:p-5">
      <div className="flex items-start justify-between gap-3">
        <div>
          <h3 className="text-base font-bold text-slate-950">{lake.name}</h3>
          <p className="text-[11px] text-slate-500">{site?.location} · mapped outline {lake.areaHa.toFixed(1)} ha · Sentinel-2, one clear scene a month</p>
        </div>
        <button type="button" onClick={onClose} aria-label="Close the lake" className="grid size-8 shrink-0 place-items-center rounded-lg text-slate-500 hover:bg-slate-100"><X size={17} /></button>
      </div>

      {!lake.measurable ? (
        <p className="mt-4 rounded-xl bg-slate-50 px-4 py-3 text-xs leading-5 text-slate-600">
          This pond is under one hectare, so only a few 10 m satellite pixels fall inside it and any measured change would be noise.
          It is followed through residents&apos; reports instead{lakeReports.length ? `: ${lakeReports.length} so far.` : '.'}
        </p>
      ) : !reliable && !showRaw ? (
        <div className="mt-4 rounded-xl border border-amber-200 bg-amber-50 px-4 py-3 text-xs leading-5 text-amber-900">
          <p className="flex items-center gap-1.5 font-semibold"><TriangleAlert size={14} />The satellite cannot follow this lake reliably</p>
          <p className="mt-1">
            Its water and its banks cannot be told apart at 10 m: the lake is narrow, shaded by trees, or green with algae. The app&apos;s water
            measure and ESA&apos;s own water layer agreed on {lake.agreement === null ? 'no' : `only ${Math.round(lake.agreement * 100)}% of the`} water in a typical month,
            and {Math.round((lake.suitableShare ?? 0) * 100)}% of clear months were of full quality. So no change or waste figures are given for it; residents&apos; reports and field visits are the way to follow it.
          </p>
          <button type="button" onClick={() => setShowRaw(true)} className="mt-2 text-[11px] font-semibold underline underline-offset-2">Show the raw measurements anyway</button>
        </div>
      ) : (
        <>
          {!reliable && <p className="mt-4 rounded-lg bg-amber-50 px-3 py-2 text-[11px] font-medium text-amber-900">Raw measurements of a lake the satellite cannot follow reliably. Do not read changes into them.</p>}
          <Timeline steps={steps} value={month} onChange={onMonth} label="Month" speed={420} className="mt-4" />

          {record?.status === 'measured' ? (
            <>
              <div className="mt-4 flex flex-wrap items-center gap-2 text-[11px] text-slate-500">
                <Badge tone={qualityNote(record)[0]} className="px-2 py-0.5 text-[10px]">{qualityNote(record)[1]}</Badge>
                <span>Scene of {record.date} · {record.validPct}% of the lake visible</span>
              </div>
              <dl className="mt-3 grid grid-cols-2 gap-2 sm:grid-cols-4">
                <Figure label="Open water" value={`${record.waterHa.toFixed(1)} ha`} detail={`± ${record.uncertaintyHa.toFixed(1)} ha at the edges`} />
                <Figure label="A year before" value={trend ? `${trend.delta >= 0 ? '+' : ''}${trend.delta.toFixed(1)} ha` : '—'} detail={trend ? VERDICT[trend.verdict] : 'Only months of full quality are compared, and one of these two is not.'} />
                <Figure label="Floating plants" value={waste ? `${(waste.floatingVegetation * 100).toFixed(1)}%` : '—'} detail={waste ? `${patches(counts.floating_vegetation)} mapped` : 'Shown for months of full quality only'} />
                <Figure label="Possible debris" value={waste ? `${(waste.debris * 100).toFixed(2)}%` : '—'} detail={waste ? `${patches(counts.debris)} mapped${findingsLoading ? '…' : ''}; not checked on the ground` : 'Shown for months of full quality only'} />
              </dl>
            </>
          ) : (
            <p className="mt-4 rounded-xl bg-slate-50 px-4 py-3 text-xs text-slate-600">
              {record?.status === 'no_scene' ? 'No Sentinel-2 image covers the whole lake this month.' : 'Clouds hid the lake in every image this month, so nothing was measured.'}
            </p>
          )}

          <div className="mt-4"><LakeMonthsChart rows={rows} month={month} /></div>
          <p className="mt-2 text-[10px] leading-4 text-slate-400">
            Water: NDWI above 0 inside the outline, the same method as the app&apos;s satellite comparisons. Plants and debris: the TerraLink
            satellite waste model, as a share of the lake&apos;s visible pixels; a patch is at least 3 pixels (300 m²), so small litter is not seen.
            Water hyacinth counts as floating plants. Use these to decide where to look, not as proof.
          </p>
        </>
      )}

      <div className="mt-4 border-t border-slate-100 pt-3">
        <h4 className="text-xs font-semibold text-slate-900">Residents&apos; reports here{month ? ` up to ${monthLabel(month)}` : ''}</h4>
        {lakeReports.length === 0 ? <p className="mt-1 text-[11px] text-slate-500">None.</p> : (
          <ul className="mt-2 divide-y divide-slate-100">
            {lakeReports.slice(0, 5).map((report) => (
              <li key={report.id} className="flex items-center justify-between gap-3 py-1.5 text-[11px]">
                <span className="min-w-0 truncate text-slate-700">{REPORT_CATEGORIES[report.category]?.label ?? 'Report'} · {String(report.observedAt).slice(0, 10)}</span>
                <span className="shrink-0 font-semibold text-slate-600">{publicReportStatus(report)?.label}</span>
              </li>
            ))}
          </ul>
        )}
      </div>
    </section>
  )
}
