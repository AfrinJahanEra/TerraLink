import { LoaderCircle } from 'lucide-react'
import { imageFraction } from '@/shared/utils/geo'

const SCAN_MS = 2200

const confidence = (report) => `${Math.round(report.aiAnalysis.confidence * 100)}%`

const FINDING_LABELS = {
  debris: 'Debris',
  floating_vegetation: 'Floating veg.',
  oil: 'Oil sheen',
}

function polygonCentroid(geometry) {
  const ring = geometry?.coordinates?.[0]
  if (!Array.isArray(ring) || ring.length < 3) return null
  const pts = ring[0][0] === ring[ring.length - 1][0] && ring[0][1] === ring[ring.length - 1][1] ? ring.slice(0, -1) : ring
  if (!pts.length) return null
  const sum = pts.reduce((acc, [lon, lat]) => [acc[0] + lon, acc[1] + lat], [0, 0])
  return { lon: sum[0] / pts.length, lat: sum[1] / pts.length }
}

/**
 * Plays an AI scan over the later satellite image, then pins each AI-verified waste report at its GPS location
 * alongside any satellite-model findings (Phase 6, BACKEND_PLAN.md §4c).
 * Remount it (change its `key`) to replay the scan.
 */
export function SatelliteWasteLayer({ site, reports, onSelect, findings = [], onSelectFinding }) {
  const spots = reports.map((report) => ({ report, at: imageFraction(site, report.latitude, report.longitude) })).filter((spot) => spot.at)
  const satSpots = findings
    .map((finding) => {
      const center = polygonCentroid(finding.geometry)
      return center ? { finding, at: imageFraction(site, center.lat, center.lon) } : null
    })
    .filter((spot) => spot?.at)
  const total = spots.length + satSpots.length

  return (
    <div className="absolute inset-0 z-[5]">
      <div className="waste-sat-sweep pointer-events-none absolute inset-0" style={{ animationDelay: `${SCAN_MS - 200}ms` }} />

      <span className="waste-fade-out pointer-events-none absolute bottom-3 left-3 inline-flex items-center gap-1.5 rounded-lg bg-slate-950/80 px-2.5 py-1.5 text-[10px] font-semibold text-green-300 backdrop-blur-sm" style={{ animationDelay: `${SCAN_MS}ms` }}>
        <LoaderCircle size={12} className="animate-spin" />AI scanning for waste
      </span>
      <span className="waste-pop pointer-events-none absolute bottom-3 left-3 inline-flex items-center gap-1.5 rounded-lg bg-slate-950/80 px-2.5 py-1.5 text-[10px] font-semibold text-white backdrop-blur-sm" style={{ animationDelay: `${SCAN_MS}ms` }}>
        <span className={total ? 'size-2 rounded-full bg-green-400' : 'size-2 rounded-full bg-slate-400'} />
        {total
          ? `${spots.length} ground ${spots.length === 1 ? 'hotspot' : 'hotspots'}${satSpots.length ? ` · ${satSpots.length} satellite ${satSpots.length === 1 ? 'finding' : 'findings'}` : ''} · click to inspect`
          : 'No waste reported at this lake'}
      </span>

      {spots.map(({ report, at }, index) => (
        <div key={report.id} className="absolute" style={{ left: `${at.x * 100}%`, top: `${at.y * 100}%` }}>
          <button
            type="button"
            onClick={() => onSelect(report.id)}
            aria-label={`Waste hotspot from ${report.id}, ${confidence(report)} confidence. Open zoom.`}
            className="waste-pop group absolute -left-5 -top-5 grid size-10 place-items-center"
            style={{ animationDelay: `${SCAN_MS + index * 180}ms` }}
          >
            <span className="absolute inset-[-8px] animate-ping rounded-full bg-green-400/30" />
            <span className="relative size-10 rounded-md border-2 border-green-400 bg-green-400/25 shadow-[0_0_18px_rgba(74,222,128,0.85)] transition group-hover:scale-110">
              <span className="absolute left-1/2 top-1/2 size-1.5 -translate-x-1/2 -translate-y-1/2 rounded-full bg-white" />
            </span>
            <span className="absolute bottom-full left-1/2 mb-1.5 -translate-x-1/2 whitespace-nowrap rounded-md bg-green-500 px-2 py-0.5 text-[10px] font-bold text-white shadow-lg">
              Waste {confidence(report)} · {report.id}
            </span>
          </button>
        </div>
      ))}

      {satSpots.map(({ finding, at }, index) => {
        const label = FINDING_LABELS[finding.waste_class] ?? finding.waste_class
        const pct = `${Math.round((finding.mean_prob ?? 0) * 100)}%`
        return (
          <div key={finding.id} className="absolute" style={{ left: `${at.x * 100}%`, top: `${at.y * 100}%` }}>
            <button
              type="button"
              onClick={() => onSelectFinding?.(finding)}
              aria-label={`Satellite finding: ${label}, ${Math.round(finding.area_m2)} m², ${pct} confidence.`}
              className="waste-pop group absolute -left-5 -top-5 grid size-10 place-items-center"
              style={{ animationDelay: `${SCAN_MS + (spots.length + index) * 180}ms` }}
            >
              <span className="relative size-10 rounded-md border-2 border-amber-400 bg-amber-400/25 shadow-[0_0_16px_rgba(251,191,36,0.75)] transition group-hover:scale-110">
                <span className="absolute left-1/2 top-1/2 size-1.5 -translate-x-1/2 -translate-y-1/2 rounded-full bg-white" />
              </span>
              <span className="absolute bottom-full left-1/2 mb-1.5 -translate-x-1/2 whitespace-nowrap rounded-md bg-amber-500 px-2 py-0.5 text-[10px] font-bold text-slate-950 shadow-lg">
                {label} · {Math.round(finding.area_m2)} m²
              </span>
            </button>
          </div>
        )
      })}
    </div>
  )
}
