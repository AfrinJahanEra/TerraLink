import { ChevronLeft, ChevronRight, LoaderCircle } from 'lucide-react'
import { useEffect, useMemo, useState } from 'react'
import { waterBodies } from '@/data/waterBodies'
import { cn } from '@/shared/utils/cn'
import { assetUrl, whenText } from './docsModel'
import SAMPLES from './pipelineSamples.json'

// --- the photo check -----------------------------------------------------------------------------------------------------

const SEVERITY = { low: 'Low', medium: 'Medium', high: 'High' }

function Boxes({ detections }) {
  return (
    <svg viewBox="0 0 100 100" preserveAspectRatio="none" aria-hidden="true" className="absolute inset-0 size-full">
      {detections.map((d, i) => (
        <rect key={i} x={d.box.x * 100} y={d.box.y * 100} width={d.box.w * 100} height={d.box.h * 100} fill="rgba(34,197,94,0.12)" stroke="#22c55e" strokeWidth="2.5" vectorEffect="non-scaling-stroke" />
      ))}
    </svg>
  )
}

function photoSteps(sample) {
  const r = sample.result
  return [
    { title: 'The photo arrives', text: 'A resident sends a photo with a map pin. The server checks it is a real image under 10 MB, turns it upright and removes its metadata (EXIF, GPS) from the copy anyone can see.' },
    { title: 'What the model is given', text: `RF-DETR Nano is given a ${SAMPLES.input_edge} × ${SAMPLES.input_edge} square: the photo is squashed to fit, not cut, so nothing at the edges is lost.` },
    { title: 'What it found', text: r.hasWaste ? `${r.detections.length} ${r.detections.length === 1 ? 'area' : 'areas'} of waste, each kept only above a score of ${SAMPLES.threshold}, the one chosen on the validation set. Plants and water ("natural") never count as waste.` : `Nothing scored above ${SAMPLES.threshold}, the threshold chosen on the validation set, so no box is drawn. On clean scenes the detector raises a false alarm 1.5% of the time.` },
    { title: 'What the page is told', text: r.hasWaste ? 'A summary, a severity from how many areas and how much of the photo they cover, and a next step. It is a suggestion: the project manager verifies the report.' : 'That there is no visible waste, and to take a closer photo. A report needs a photo with waste in it before it can be sent.' },
  ]
}

function PhotoVisual({ sample, step }) {
  const r = sample.result
  if (step === 3) {
    return (
      <div className="flex h-full flex-col justify-center gap-3 rounded-xl border border-slate-200 bg-white p-5">
        <p className={cn('text-sm font-bold', r.hasWaste ? 'text-rose-700' : 'text-emerald-700')}>{r.hasWaste ? 'Waste found' : 'No waste found'}</p>
        <p className="text-[15px] leading-6 text-slate-800">{r.summary}</p>
        {r.hasWaste && (
          <dl className="grid grid-cols-3 gap-3 text-sm">
            <div><dt className="text-xs text-slate-500">Severity</dt><dd className="font-semibold text-slate-900">{SEVERITY[r.severity] ?? r.severity}</dd></div>
            <div><dt className="text-xs text-slate-500">Covers</dt><dd className="font-semibold tabular-nums text-slate-900">{r.coverage}%</dd></div>
            <div><dt className="text-xs text-slate-500">Most sure</dt><dd className="font-semibold tabular-nums text-slate-900">{Math.round(r.confidence * 100)}%</dd></div>
          </dl>
        )}
        {r.types.length > 0 && <p className="text-xs text-slate-500">Types: {r.types.join(', ')}</p>}
        <p className="rounded-lg bg-brand-50 px-3 py-2 text-sm text-brand-900"><strong className="font-semibold">Next step:</strong> {r.recommendation}</p>
      </div>
    )
  }
  const square = step === 1
  return (
    <figure className="flex h-full flex-col">
      <div className={cn('relative mx-auto overflow-hidden rounded-xl bg-slate-100', square ? 'aspect-square w-full max-w-[19rem]' : 'w-full')}>
        <img src={assetUrl(square ? sample.input : sample.image)} alt={square ? `The ${SAMPLES.input_edge} pixel square the model is given` : sample.title} width={square ? SAMPLES.input_edge : sample.width} height={square ? SAMPLES.input_edge : sample.height} loading="lazy" className="block h-auto w-full" />
        {step === 2 && <Boxes detections={r.detections} />}
      </div>
      {step === 2 && r.detections.length > 0 && (
        <ul className="mt-2 flex flex-wrap gap-1.5">
          {r.detections.map((d, i) => <li key={i} className="rounded-full bg-emerald-50 px-2 py-0.5 text-[11px] font-semibold text-emerald-800 ring-1 ring-inset ring-emerald-200">{d.label} {Math.round(d.confidence * 100)}%</li>)}
        </ul>
      )}
      <figcaption className="mt-2 text-[11px] text-slate-400">{sample.title}. {sample.credit}.</figcaption>
    </figure>
  )
}

function Stepper({ steps, step, onStep }) {
  return (
    <ol className="space-y-1.5">
      {steps.map((item, index) => (
        <li key={item.title}>
          <button type="button" onClick={() => onStep(index)} aria-current={index === step ? 'step' : undefined} className={cn('flex w-full gap-3 rounded-lg px-3 py-2.5 text-left transition', index === step ? 'bg-white shadow-sm ring-1 ring-slate-200' : 'hover:bg-white/70')}>
            <span className={cn('grid size-6 shrink-0 place-items-center rounded-full text-xs font-bold', index === step ? 'bg-brand-700 text-white' : index < step ? 'bg-brand-100 text-brand-800' : 'bg-slate-200 text-slate-600')}>{index + 1}</span>
            <span className="min-w-0">
              <span className={cn('block text-sm font-semibold', index === step ? 'text-slate-900' : 'text-slate-600')}>{item.title}</span>
              {index === step && <span className="mt-1 block text-[13px] leading-5 text-slate-600">{item.text}</span>}
            </span>
          </button>
        </li>
      ))}
    </ol>
  )
}

/** The phone-photo check, step by step, on the demo's sample photos, with what the real detector returned for each. */
function PhotoPipeline() {
  const [sampleId, setSampleId] = useState(SAMPLES.samples[0].id)
  const [step, setStep] = useState(2)
  const sample = SAMPLES.samples.find((item) => item.id === sampleId)
  const steps = photoSteps(sample)
  const arrow = 'grid size-8 place-items-center rounded-full text-slate-600 hover:bg-white disabled:opacity-30'
  return (
    <div className="rounded-2xl border border-slate-200 bg-slate-50 p-4 sm:p-5 print:break-inside-avoid">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <p className="text-sm font-bold text-slate-900">The photo check, on real photos</p>
        <div role="tablist" aria-label="Sample photo" className="flex flex-wrap gap-1">
          {SAMPLES.samples.map((item) => (
            <button key={item.id} type="button" role="tab" aria-selected={item.id === sampleId} onClick={() => setSampleId(item.id)} className={cn('rounded-full px-3 py-1 text-xs font-semibold transition', item.id === sampleId ? 'bg-brand-700 text-white' : 'bg-white text-slate-600 ring-1 ring-slate-200 hover:text-slate-900')}>
              {item.title.split(',')[0]}
            </button>
          ))}
        </div>
      </div>
      <div className="mt-4 grid gap-5 md:grid-cols-[minmax(0,1fr)_minmax(0,1.1fr)]">
        <div className="flex flex-col justify-between gap-3">
          <Stepper steps={steps} step={step} onStep={setStep} />
          <div className="flex items-center gap-1 print:hidden">
            <button type="button" onClick={() => setStep((s) => Math.max(0, s - 1))} disabled={step === 0} aria-label="Previous step" className={arrow}><ChevronLeft size={18} /></button>
            <button type="button" onClick={() => setStep((s) => Math.min(steps.length - 1, s + 1))} disabled={step === steps.length - 1} aria-label="Next step" className={arrow}><ChevronRight size={18} /></button>
          </div>
        </div>
        <PhotoVisual sample={sample} step={step} />
      </div>
      <p className="mt-4 border-t border-slate-200 pt-3 text-[11px] leading-4 text-slate-500">
        Saved from the real detector ({SAMPLES.model}, version <code className="font-mono">{SAMPLES.model_version}</code>) {whenText(SAMPLES.generated_at)}. It took {sample.ms} ms on the computer that saved it; nothing here is drawn by hand.
      </p>
    </div>
  )
}

// --- the satellite segmenter ---------------------------------------------------------------------------------------------

const CLASSES = {
  debris: { label: 'Floating debris', color: '#e11d48' },
  floating_vegetation: { label: 'Floating plants', color: '#16a34a' },
  oil: { label: 'Oil', color: '#7c3aed' },
}
const LAKES = ['hatirjheel', 'gulshan-baridhara-lake']

/** Lake outline and detected areas in one SVG, with east–west distances shrunk by the cosine of the latitude. */
function LakeMap({ lake, areas }) {
  const ring = lake.ring
  const lats = ring.map(([lat]) => lat)
  const lons = ring.map(([, lon]) => lon)
  const [minLat, maxLat, minLon, maxLon] = [Math.min(...lats), Math.max(...lats), Math.min(...lons), Math.max(...lons)]
  const k = Math.cos(((minLat + maxLat) / 2) * Math.PI / 180)
  const width = (maxLon - minLon) * k
  const height = maxLat - minLat
  const scale = 100 / Math.max(width, height)
  const x = (lon) => (lon - minLon) * k * scale
  const y = (lat) => (maxLat - lat) * scale
  const outline = ring.map(([lat, lon]) => `${x(lon).toFixed(2)},${y(lat).toFixed(2)}`).join(' ')
  return (
    <svg viewBox={`-2 -2 ${width * scale + 4} ${height * scale + 4}`} role="img" aria-label={`${lake.name}: outline and the areas the segmenter found`} className="h-auto max-h-80 w-full">
      <polygon points={outline} fill="#e0f2fe" stroke="#0284c7" strokeWidth="0.35" />
      {areas.map((area, i) => {
        // A few hundred m² on a lake of many hectares would be a speck: each area is a dot at its centre, sized by its
        // area but never smaller than can be seen.
        const points = area.g[0]
        const cx = points.reduce((sum, [lon]) => sum + x(lon), 0) / points.length
        const cy = points.reduce((sum, [, lat]) => sum + y(lat), 0) / points.length
        const r = Math.max(1.4, Math.sqrt(area.areaM2 / Math.PI) * (scale / 111320))
        return (
          <circle key={i} cx={cx} cy={cy} r={r} fill={CLASSES[area.c]?.color ?? '#64748b'} fillOpacity="0.85" stroke="white" strokeWidth="0.3">
            <title>{`${CLASSES[area.c]?.label ?? area.c}: ${Math.round(area.areaM2)} m², ${Math.round(area.p * 100)}% sure`}</title>
          </circle>
        )
      })}
    </svg>
  )
}

const monthName = (key) => new Intl.DateTimeFormat('en-GB', { month: 'long', year: 'numeric', timeZone: 'UTC' }).format(new Date(`${key}-01T00:00:00Z`))

/** The satellite segmenter's saved monthly results on a lake: pick a month, see what it marked and how much. */
function SatellitePipeline() {
  const [lakeId, setLakeId] = useState(LAKES[0])
  const [data, setData] = useState({ id: null, months: null, error: false })
  const [month, setMonth] = useState(null)
  const lake = waterBodies[lakeId]

  useEffect(() => {
    let live = true
    fetch(assetUrl(`/atlas/lakes/${lakeId}.json`))
      .then((response) => (response.ok ? response.json() : Promise.reject(new Error(String(response.status)))))
      .then((json) => { if (live) setData({ id: lakeId, months: json.months ?? {}, error: false }) })
      .catch(() => { if (live) setData({ id: lakeId, months: null, error: true }) })
    return () => { live = false }
  }, [lakeId])

  const months = useMemo(() => (data.id === lakeId && data.months ? Object.keys(data.months).filter((key) => data.months[key].length).sort().reverse() : []), [data, lakeId])
  const shown = month && months.includes(month) ? month : months[0]
  const areas = shown ? data.months[shown] : []
  const totals = Object.entries(CLASSES).map(([key, info]) => {
    const found = areas.filter((area) => area.c === key)
    return { key, ...info, count: found.length, m2: found.reduce((sum, area) => sum + area.areaM2, 0) }
  }).filter((row) => row.count)
  const loading = data.id !== lakeId && !data.error

  return (
    <div className="rounded-2xl border border-slate-200 bg-slate-50 p-4 sm:p-5 print:break-inside-avoid">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <p className="text-sm font-bold text-slate-900">The satellite check, on a real lake</p>
        <div className="flex flex-wrap items-center gap-2">
          <div role="tablist" aria-label="Lake" className="flex gap-1">
            {LAKES.map((id) => (
              <button key={id} type="button" role="tab" aria-selected={id === lakeId} onClick={() => { setLakeId(id); setMonth(null) }} className={cn('rounded-full px-3 py-1 text-xs font-semibold transition', id === lakeId ? 'bg-brand-700 text-white' : 'bg-white text-slate-600 ring-1 ring-slate-200 hover:text-slate-900')}>
                {waterBodies[id].name.replace(' Lake', '')}
              </button>
            ))}
          </div>
          {months.length > 0 && (
            <label className="text-xs font-semibold text-slate-600">
              <span className="sr-only">Month</span>
              <select value={shown} onChange={(event) => setMonth(event.target.value)} className="h-7 rounded-md border border-slate-200 bg-white px-2 text-xs">
                {months.map((key) => <option key={key} value={key}>{monthName(key)}</option>)}
              </select>
            </label>
          )}
        </div>
      </div>
      <div className="mt-4 grid gap-5 md:grid-cols-[minmax(0,1fr)_minmax(0,1.1fr)]">
        <ol className="space-y-3 text-[13px] leading-5 text-slate-600">
          <li><strong className="font-semibold text-slate-900">1. A Sentinel-2 scene.</strong> The clearest scene of the month over the lake: 11 bands of light, 10 to 60 m a pixel.</li>
          <li><strong className="font-semibold text-slate-900">2. Cut into tiles.</strong> 224 × 224 pixel tiles, so a lake and its shore fit in one or a few.</li>
          <li><strong className="font-semibold text-slate-900">3. Every pixel labelled.</strong> SegFormer-B0 marks each pixel as debris, floating plants, oil, water or other (macro F1 0.893 on its test set, 28 ms a tile).</li>
          <li><strong className="font-semibold text-slate-900">4. Areas on the lake.</strong> Neighbouring pixels of a kind join into areas, measured in m², each with how sure the model was.</li>
          {totals.length > 0 && (
            <li className="rounded-lg bg-white p-3 ring-1 ring-slate-200">
              <p className="text-xs font-semibold text-slate-500">{monthName(shown)}</p>
              <ul className="mt-1.5 space-y-1">
                {totals.map((row) => (
                  <li key={row.key} className="flex items-center justify-between gap-3">
                    <span className="inline-flex items-center gap-2"><span aria-hidden="true" className="size-2.5 rounded-sm" style={{ background: row.color }} />{row.label}</span>
                    <span className="tabular-nums text-slate-900">{row.count} {row.count === 1 ? 'area' : 'areas'} · {Math.round(row.m2).toLocaleString('en')} m²</span>
                  </li>
                ))}
              </ul>
            </li>
          )}
        </ol>
        <div className="grid min-h-48 place-items-center rounded-xl bg-white p-3 ring-1 ring-slate-200">
          {loading && <LoaderCircle className="animate-spin text-brand-700" aria-label="Loading the lake" />}
          {data.error && <p className="text-sm text-slate-500">The saved results for this lake could not be loaded.</p>}
          {!loading && !data.error && <LakeMap lake={lake} areas={areas} />}
        </div>
      </div>
      <p className="mt-4 border-t border-slate-200 pt-3 text-[11px] leading-4 text-slate-500">
        Saved monthly results of the satellite segmenter for {months.length} months at {lake.name}, the same files the water atlas draws. A satellite finding is a reason to look, not proof: a person checks it on the ground.
      </p>
    </div>
  )
}

/** A ```pipeline:waste or ```pipeline:satellite block. */
export function Pipeline({ kind }) {
  if (kind === 'waste') return <PhotoPipeline />
  if (kind === 'satellite') return <SatellitePipeline />
  return null
}
