import { VERDICT } from '../../constants/observations'
import { cn } from '../../utils/cn'
import { formatAcquired, formatHa, formatPercent, formatSignedHa } from '../../utils/observations'

function Figure({ label, value, detail }) {
  return (
    <div className="bg-white p-3">
      <dt className="text-[11px] text-slate-500">{label}</dt>
      <dd className="mt-1 text-lg font-semibold tracking-tight text-slate-950">{value}</dd>
      {detail && <dd className="mt-0.5 text-[11px] text-slate-400">{detail}</dd>}
    </div>
  )
}

/** Measured water area on each date, the change, and what the change means. */
export function AreaChangeSummary({ earlier, later, result }) {
  const verdict = VERDICT[result.verdict]
  const unreliable = result.verdict === 'not_reliable'

  return (
    <div className="space-y-4">
      <dl className={cn('grid grid-cols-2 gap-px overflow-hidden rounded-lg border border-slate-200 bg-slate-200', unreliable && 'opacity-60')}>
        <Figure label={`Earlier · ${formatAcquired(earlier.acquiredAt).date}`} value={formatHa(earlier.waterAreaM2)} detail={`± ${formatHa(earlier.uncertaintyM2)}`} />
        <Figure label={`Later · ${formatAcquired(later.acquiredAt).date}`} value={formatHa(later.waterAreaM2)} detail={`± ${formatHa(later.uncertaintyM2)}`} />
        <Figure label="Change" value={unreliable ? 'Not reported' : formatSignedHa(result.deltaM2)} detail={unreliable ? '' : `± ${formatHa(result.uncertaintyM2)}`} />
        <Figure label="Change in %" value={unreliable ? 'Not reported' : formatPercent(result.percent)} detail={result.percent === null && !unreliable ? 'Earlier area is zero' : ''} />
      </dl>
      <p className="text-xs leading-5 text-slate-600"><strong className="font-semibold text-slate-900">{verdict.label}{!unreliable && !result.reliable ? ', indicative' : ''}.</strong> {verdict.detail}</p>
      <p className="text-[11px] leading-5 text-slate-400">Open water inside the mapped outline, measured from 10 m pixels. ± is the error at the water&apos;s edge.</p>
    </div>
  )
}
