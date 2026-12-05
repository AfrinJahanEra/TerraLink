import { ArrowRight, Layers, ScanLine } from 'lucide-react'
import { useState } from 'react'
import { Link } from 'react-router-dom'
import { VERDICT } from '../../constants/observations'
import { formatAcquired, formatHa, formatPercent, formatSignedHa } from '../../utils/observations'
import { PhotoImage } from '../community/PhotoImage'
import { Badge } from '../ui/Badge'
import { Button } from '../ui/Button'

const verdictTone = { decrease: 'amber', increase: 'brand', within_uncertainty: 'brand', not_reliable: 'neutral' }

/** One frame, two dates: drag the handle to wipe from the earlier image to the later one. */
function SwipeCompare({ earlier, later }) {
  const [split, setSplit] = useState(50)
  const earlierDate = formatAcquired(earlier.acquiredAt).date
  const laterDate = formatAcquired(later.acquiredAt).date
  return (
    <div>
      <div className="relative aspect-[3/2] overflow-hidden rounded-md bg-slate-100">
        <PhotoImage photoId={earlier.imageKeys.rgb} alt={`Earlier satellite image from ${earlierDate}`} />
        <div className="absolute inset-0" style={{ clipPath: `inset(0 0 0 ${split}%)` }}>
          <PhotoImage photoId={later.imageKeys.rgb} alt={`Later satellite image from ${laterDate}`} />
        </div>
        <span aria-hidden="true" className="pointer-events-none absolute inset-y-0 w-0.5 bg-white shadow" style={{ left: `${split}%` }} />
        <span className="absolute left-2 top-2 rounded-sm bg-slate-950/80 px-2 py-1 text-[12px] font-semibold text-white">Earlier · {earlierDate}</span>
        <span className="absolute right-2 top-2 rounded-sm bg-slate-950/80 px-2 py-1 text-[12px] font-semibold text-white">Later · {laterDate}</span>
      </div>
      <label className="mt-3 flex items-center gap-3 text-[13px] font-semibold text-slate-800">
        <span className="shrink-0">Earlier</span>
        <input type="range" min="0" max="100" value={split} onChange={(event) => setSplit(Number(event.target.value))} aria-label="Compare earlier and later image" className="h-2 w-full accent-brand-600" />
        <span className="shrink-0">Later</span>
      </label>
    </div>
  )
}

/** Latest saved measurement for a water body, or an honest "not measured yet" with a way to run one. */
export function MeasuredComparison({ site, showActions = true }) {
  const saved = site.measured

  if (!saved && !showActions) return null
  if (!saved) {
    return (
      <section className="flex flex-col gap-4 rounded-md border border-slate-200 bg-white p-5 shadow-card sm:flex-row sm:items-center sm:justify-between">
        <div className="flex items-start gap-3">
          <span className="grid size-9 shrink-0 place-items-center rounded-lg bg-slate-100 text-slate-600"><ScanLine size={17} /></span>
          <div><h2 className="text-sm font-semibold text-slate-900">Water-area change: not yet measured</h2><p className="mt-1 max-w-xl text-xs leading-5 text-slate-500">Compare two dated Sentinel-2 images of this water body. TerraLink measures the water inside the mapped outline on each date and reports the difference with its uncertainty.</p></div>
        </div>
        <Button as={Link} to={`/compare/${site.id}`} className="shrink-0"><Layers size={15} />Run satellite comparison</Button>
      </section>
    )
  }

  const { earlier, later, result } = saved
  const unreliable = result.verdict === 'not_reliable'
  return (
    <section className="rounded-md border border-slate-200 bg-white shadow-card" aria-label="Measured comparison">
      <div className="flex flex-col gap-3 border-b border-slate-100 px-5 py-4 sm:flex-row sm:items-center sm:justify-between">
        <div><h2 className="text-sm font-semibold text-slate-900">Measured water area</h2><p className="mt-0.5 text-xs text-slate-400">Saved by {saved.savedBy} · Sentinel-2, NDWI inside the mapped outline</p></div>
        <Badge tone={verdictTone[result.verdict]} className="self-start sm:self-auto">{VERDICT[result.verdict].label}</Badge>
      </div>
      <div className="grid gap-5 p-5">
        <SwipeCompare earlier={earlier} later={later} />
        <div className="flex flex-col">
          <dl className="grid grid-cols-2 gap-x-4 gap-y-4 text-xs sm:grid-cols-4">
            <div><dt className="text-slate-400">Earlier water area</dt><dd className="mt-0.5 text-lg font-bold text-slate-900">{formatHa(earlier.waterAreaM2)}</dd></div>
            <div><dt className="text-slate-400">Later water area</dt><dd className="mt-0.5 text-lg font-bold text-slate-900">{formatHa(later.waterAreaM2)}</dd></div>
            <div><dt className="text-slate-400">Change</dt><dd className="mt-0.5 text-lg font-bold text-slate-900">{unreliable ? 'Not reported' : `${formatSignedHa(result.deltaM2)}`}</dd></div>
            <div><dt className="text-slate-400">Percent</dt><dd className="mt-0.5 text-lg font-bold text-slate-900">{unreliable ? 'Not reported' : formatPercent(result.percent)}</dd></div>
          </dl>
          <p className="mt-4 text-xs leading-5 text-slate-500">{VERDICT[result.verdict].detail} Uncertainty ± {formatHa(result.uncertaintyM2)}.{result.reliable ? '' : ' Treat as indicative.'}</p>
          {showActions && <Button as={Link} to={`/compare/${site.id}?from=${earlier.requestedDate}&to=${later.requestedDate}&w=${earlier.windowDays}`} variant="secondary" className="mt-4 self-start">Open full comparison <ArrowRight size={15} /></Button>}
        </div>
      </div>
    </section>
  )
}
