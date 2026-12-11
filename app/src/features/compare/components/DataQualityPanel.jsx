import { MAX_SEASON_GAP_DAYS, METHOD, MIN_RELIABLE_AREA_HA, QUALITY } from '@/domain/observations'
import { formatAcquired, formatHa } from '@/domain/observationFormat'
import { Badge } from '@/shared/components/Badge'

const qualityTone = { suitable: 'emerald', limited: 'amber', unavailable: 'slate' }

/** What a reader needs to judge whether the numbers can be trusted. */
export function DataQualityPanel({ site, earlier, later, result }) {
  const hasDynamicWorld = earlier?.dwWaterAreaM2 != null || later?.dwWaterAreaM2 != null
  const hasWasteSummary = earlier?.wasteSummary?.shares || later?.wasteSummary?.shares
  const formatWasteShares = (o) => {
    const shares = o?.wasteSummary?.shares
    if (!shares) return 'Not scanned'
    const veg = ((shares.floating_vegetation ?? 0) * 100).toFixed(1)
    const deb = ((shares.debris ?? 0) * 100).toFixed(1)
    return `Veg ${veg}% · Debris ${deb}%`
  }
  const rows = [
    ['Taken', (o) => formatAcquired(o.acquiredAt).date],
    ['Cloud cover', (o) => (o.cloudCover === null ? 'Unknown' : `${o.cloudCover.toFixed(1)}%`)],
    ['Lake visible', (o) => `${o.validPercent}%`],
    ['ESA water layer', (o) => `${formatHa(o.sclWaterAreaM2)}, ${Math.round(o.agreement * 100)}% agree`],
    ...(hasDynamicWorld
      ? [['Dynamic World', (o) => (o.dwWaterAreaM2 == null ? 'Unavailable' : `${formatHa(o.dwWaterAreaM2)}${o.dwAgreement != null ? `, ${Math.round(o.dwAgreement * 100)}% agree` : ''}`)]]
      : []),
    ...(hasWasteSummary ? [['Satellite waste', formatWasteShares]] : []),
    ['Image quality', (o) => <Badge tone={qualityTone[o.quality]} className="px-2 py-0.5 text-[10px]">{QUALITY[o.quality].label}</Badge>],
    ['Scene', (o) => <span className="break-all font-mono text-[10px] font-normal text-slate-500">{o.sceneId}</span>],
  ]
  const notes = [
    ['Images', 'The clearest Sentinel-2 scene near each date that covers the whole outline. Compare the same time of year, because the water level follows the monsoon.'],
    ['Method', `${METHOD.label}. A pixel is water when NDWI is above ${METHOD.threshold}; cloud, shadow and no-data pixels are left out.`],
    ['Study area', `The mapped outline (${site.area}) plus ${METHOD.bufferMeters} m for geolocation error, the same on both dates.`],
    ['Uncertainty', 'Half the area of water pixels that touch land, because those pixels are only partly water.'],
    ['Seasonal gap', `${result.seasonGapDays} days apart in the yearly cycle. Keep this under ${MAX_SEASON_GAP_DAYS} days.`],
    ['Size limit', `Below ${MIN_RELIABLE_AREA_HA} ha a water body is only a few pixels wide, so it is reported as not reliable.`],
    ['Not detected', 'Floating plants and very muddy water can look like land. Satellite data cannot show pollution or its cause.'],
  ]

  return (
    <div className="space-y-4">
      <p className="text-xs leading-5 text-slate-500">Use this to decide where to look closer, not as proof of damage.</p>

      {result.warnings.length > 0 && (
        <ul className="space-y-2">
          {result.warnings.map((warning) => <li key={warning} className="rounded-lg border border-amber-200 bg-amber-50 px-3 py-2.5 text-xs leading-5 text-amber-900">{warning}</li>)}
        </ul>
      )}

      <table className="w-full text-xs">
        <thead>
          <tr className="border-b border-slate-100">
            <th scope="col" className="sr-only">Measure</th>
            <th scope="col" className="pb-2 pr-3 text-left text-[11px] font-semibold text-slate-500">Earlier</th>
            <th scope="col" className="pb-2 text-left text-[11px] font-semibold text-slate-500">Later</th>
          </tr>
        </thead>
        <tbody className="divide-y divide-slate-100">
          {rows.map(([label, render]) => (
            <tr key={label}>
              <th scope="row" className="py-2 pr-3 text-left align-top font-normal text-slate-500">{label}</th>
              <td className="py-2 pr-3 align-top font-medium text-slate-800">{render(earlier)}</td>
              <td className="py-2 align-top font-medium text-slate-800">{render(later)}</td>
            </tr>
          ))}
        </tbody>
      </table>

      <dl className="space-y-3 border-t border-slate-100 pt-4 text-xs">
        {notes.map(([term, text]) => <div key={term}><dt className="font-semibold text-slate-700">{term}</dt><dd className="mt-0.5 leading-5 text-slate-600">{text}</dd></div>)}
      </dl>
    </div>
  )
}
