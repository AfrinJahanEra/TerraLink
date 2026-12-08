import { LoaderCircle } from 'lucide-react'
import { useState } from 'react'
import { useEnhancedImage } from '@/features/compare/hooks/useImagery'
import { usePhoto } from '@/shared/hooks/usePhoto'
import { cn } from '@/shared/utils/cn'
import { formatAcquired } from '@/domain/observationFormat'
import { formatShortDate } from '@/shared/utils/dates'
import { CapsuleSwitch } from '@/shared/components/CapsuleTabs'
import { AerialView } from './AerialView'
import { SatelliteWasteLayer } from './SatelliteWasteLayer'

const WIDTH = 720
const HEIGHT = 480
const MODES = [{ id: 'swipe', label: 'Swipe' }, { id: 'side', label: 'Side by side' }, { id: 'aerial', label: 'Aerial' }]
const FRAME = 'relative aspect-[3/2] overflow-hidden rounded-xl bg-slate-100 ring-1 ring-slate-200'

/** Draws the mapped outline in the same lon/lat box the images were rendered in, so it sits exactly on the water. */
function Outline({ site }) {
  const [west, south, east, north] = site.imageBox
  const toPoint = ([lat, lon]) => `${(((lon - west) / (east - west)) * WIDTH).toFixed(1)},${(((north - lat) / (north - south)) * HEIGHT).toFixed(1)}`
  const path = [site.boundary, ...site.boundaryHoles].map((ring) => `M${ring.map(toPoint).join('L')}Z`).join(' ')
  return (
    <svg viewBox={`0 0 ${WIDTH} ${HEIGHT}`} preserveAspectRatio="none" className="pointer-events-none absolute inset-0 size-full" aria-hidden="true">
      <path d={path} fill="none" stroke="#ffffff" strokeWidth="2" vectorEffect="non-scaling-stroke" fillRule="evenodd" />
    </svg>
  )
}

function PaneState({ run, side, onUseSuggestion }) {
  return (
    <div className="absolute inset-0 grid place-items-center bg-slate-100 p-5 text-center">
      {run.state === 'none' ? (
        <div>
          <p className="text-xs font-semibold text-slate-700">No clear image near this date</p>
          {run.suggestion && <button type="button" onClick={() => onUseSuggestion(side, run.suggestion.date)} className="mt-3 h-8 rounded-full border border-slate-300 bg-white px-3.5 text-xs font-semibold text-slate-700 hover:border-slate-400">Use {formatShortDate(run.suggestion.date)}</button>}
        </div>
      ) : run.state === 'error' ? (
        <div className="max-w-xs"><p className="text-xs font-semibold text-slate-700">The image could not be loaded</p><p className="mt-1 text-[11px] leading-4 text-slate-500">{run.message}</p></div>
      ) : (
        <div><LoaderCircle size={20} className="mx-auto animate-spin text-slate-500" /><p className="mt-2 text-xs font-semibold text-slate-700">{run.message || 'Starting'}</p><p className="mt-1 text-[11px] text-slate-400">The first run can take about half a minute.</p></div>
      )}
    </div>
  )
}

function Pane({ run, label, site, showMask, showOutline, sharpen, onUseSuggestion }) {
  const observation = run.observation
  const rgb = usePhoto(observation?.imageKeys.rgb)
  const mask = usePhoto(observation?.imageKeys.mask)
  const display = useEnhancedImage(rgb.url, sharpen)

  if (run.state !== 'done' || !observation) return <PaneState run={run} side={label === 'Earlier' ? 'from' : 'to'} onUseSuggestion={onUseSuggestion} />
  return (
    <>
      {rgb.url ? <img src={display} alt={`${label} satellite image of ${site.name} from ${formatAcquired(observation.acquiredAt).date}`} className="absolute inset-0 size-full object-cover" draggable={false} /> : <div className="absolute inset-0 animate-pulse bg-slate-200" />}
      {showMask && mask.url && <img src={mask.url} alt="" className="absolute inset-0 size-full object-cover" style={{ imageRendering: 'pixelated' }} draggable={false} />}
      {showOutline && <Outline site={site} />}
    </>
  )
}

function DateChip({ label, run, className }) {
  return <span className={cn('pointer-events-none absolute top-2.5 z-10 rounded-full bg-slate-950/70 px-2.5 py-1 text-[11px] font-semibold text-white', className)}>{run.observation ? `${label} · ${formatAcquired(run.observation.acquiredAt).date}` : label}</span>
}

function Toggle({ pressed, onChange, children }) {
  return (
    <label className="inline-flex cursor-pointer items-center gap-1.5 text-xs font-medium text-slate-600 hover:text-slate-900">
      <input type="checkbox" checked={pressed} onChange={(event) => onChange(event.target.checked)} className="size-3.5 cursor-pointer accent-slate-800" />{children}
    </label>
  )
}

/**
 * The two dated images of one water body over the same extent: swipe between them, see them side by side, or
 * look at a high-resolution aerial photo. `maxHeight` keeps the 3:2 image within the screen, so the swipe
 * handle is always in view.
 */
export function ComparisonViewer({ site, earlier, later, onUseSuggestion, wasteReports = [], onSelectHotspot, maxHeight = 'calc(100svh - 20rem)' }) {
  const [mode, setMode] = useState('swipe')
  const [position, setPosition] = useState(50)
  const [showMask, setShowMask] = useState(true)
  const [showOutline, setShowOutline] = useState(true)
  const [showWaste, setShowWaste] = useState(true)
  const [sharpen, setSharpen] = useState(true)
  const ready = earlier.state === 'done' && later.state === 'done'
  const wasteLayer = ready && showWaste ? <SatelliteWasteLayer key={site.id} site={site} reports={wasteReports} onSelect={onSelectHotspot} /> : null
  const paneProps = { site, showMask, showOutline, sharpen, onUseSuggestion }
  // Until both dates have an image there is nothing to swipe between, so each date shows its own progress.
  // The aerial photo does not depend on the satellite runs, so it is always available.
  const view = mode === 'aerial' || ready ? mode : 'side'
  const satellite = view !== 'aerial'
  const legend = [
    satellite && showMask && ['size-2.5 rounded-sm bg-cyan-500/70', 'Water'],
    satellite && showMask && ['size-2.5 rounded-sm bg-slate-500/70', 'Cloud or no data'],
    satellite && showOutline && ['h-0.5 w-3.5 bg-slate-700', 'Mapped outline'],
    (!satellite || showWaste) && wasteReports.length > 0 && ['size-2.5 rounded-sm border-2 border-green-500 bg-green-400/25', 'Waste spot, from a ground photo'],
  ].filter(Boolean)

  return (
    <section aria-label="Satellite images" className="mx-auto space-y-3" style={{ maxWidth: `max(18rem, calc((${maxHeight}) * ${view === 'side' ? 3 : 1.5}))` }}>
      <div className="flex flex-wrap items-center justify-between gap-2">
        <CapsuleSwitch label="View" size="sm" options={MODES} value={mode} onChange={setMode} />
        {mode !== 'aerial' && (
          <div role="group" aria-label="Layers" className="flex flex-wrap items-center gap-x-4 gap-y-1">
            <Toggle pressed={showMask} onChange={setShowMask}>Water mask</Toggle>
            <Toggle pressed={showOutline} onChange={setShowOutline}>Outline</Toggle>
            <Toggle pressed={showWaste} onChange={setShowWaste}>Waste spots</Toggle>
            <Toggle pressed={sharpen} onChange={setSharpen}>Sharpen</Toggle>
          </div>
        )}
      </div>

      {view === 'aerial' ? (
        <div className={cn(FRAME, 'bg-slate-900')}>
          <AerialView site={site} reports={wasteReports} onSelect={onSelectHotspot} />
        </div>
      ) : view === 'side' ? (
        <div className="grid gap-2 md:grid-cols-2">
          {[['Earlier', earlier], ['Later', later]].map(([label, run]) => (
            <div key={label} className={FRAME}>
              <Pane run={run} label={label} {...paneProps} />
              {label === 'Later' && wasteLayer}
              <DateChip label={label} run={run} className="left-2.5" />
            </div>
          ))}
        </div>
      ) : (
        <div className={FRAME}>
          <div className="absolute inset-0"><Pane run={earlier} label="Earlier" {...paneProps} /></div>
          <div className="absolute inset-0" style={{ clipPath: `inset(0 0 0 ${position}%)` }}><Pane run={later} label="Later" {...paneProps} />{wasteLayer}</div>
          <DateChip label="Earlier" run={earlier} className="left-2.5" />
          <DateChip label="Later" run={later} className="right-2.5" />
          <div className="pointer-events-none absolute inset-y-0 z-10 w-0.5 bg-white shadow-[0_0_0_1px_rgba(15,23,42,0.3)]" style={{ left: `${position}%` }} />
          <input type="range" min="0" max="100" value={position} onChange={(event) => setPosition(Number(event.target.value))} aria-label="Swipe between the earlier and later image" className="absolute inset-x-0 bottom-3 z-20 mx-auto w-[min(90%,520px)] accent-white" />
        </div>
      )}

      <div className="flex flex-wrap items-center gap-x-4 gap-y-1 text-[11px] text-slate-500">
        {legend.map(([swatch, label]) => <span key={label} className="inline-flex items-center gap-1.5"><span aria-hidden="true" className={swatch} />{label}</span>)}
        <span className="ml-auto text-slate-400">{satellite ? `Contains modified Copernicus Sentinel data${sharpen ? ', sharpened' : ''}` : 'Aerial: Esri World Imagery (Maxar, Earthstar Geographics)'}</span>
      </div>
    </section>
  )
}
