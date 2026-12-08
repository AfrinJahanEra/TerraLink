import { useState } from 'react'
import { Link } from 'react-router-dom'
import { usePhoto } from '@/shared/hooks/usePhoto'
import { cn } from '@/shared/utils/cn'
import { formatBdt } from '@/shared/utils/currency'

const SHOWN = 6
const dayMonth = (date) => {
  const day = new Date(`${date}T00:00:00`)
  return `${String(day.getDate()).padStart(2, '0')} ${day.toLocaleDateString('en-US', { month: 'short' })}`
}

/** A payment's description; when a photo of its receipt was kept, the description opens it. */
function Description({ item, onOpenPhoto }) {
  const { url, state } = usePhoto(item.receiptPhotos?.[0]?.id)
  return state === 'ready'
    ? <button type="button" onClick={() => onOpenPhoto(url)} className="truncate text-left text-slate-700 underline decoration-slate-300 underline-offset-2 hover:text-slate-950">{item.description}</button>
    : <span className="truncate text-slate-700">{item.description}</span>
}

/**
 * One lake's money as a paper receipt: its budget, every payment approved there (newest first), then what was spent and
 * what is left. Money given to the lake when a request was approved shows under the budget.
 */
export function LakeReceipt({ row, items, canPlan, onEdit, onOpenPhoto }) {
  const [showAll, setShowAll] = useState(false)
  const shown = showAll ? items : items.slice(0, SHOWN)
  const added = items.reduce((sum, item) => sum + Number(item.lakeBudgetAdded || 0), 0)
  const over = row.remaining < 0

  return (
    <article className="paper-shadow">
      <div className="receipt-cut bg-white px-5 pb-8 pt-5">
        <header className="text-center">
          <h3 className="text-sm font-semibold text-slate-900"><Link to={`/sites/${row.id}`} className="hover:text-brand-800">{row.name}</Link></h3>
          {row.location && <p className="mt-0.5 text-[11px] text-slate-400">{row.location}</p>}
        </header>

        <div className="mt-4 border-t border-dashed border-slate-300 pt-3 text-xs">
          <div className="flex items-center justify-between gap-3">
            <span className="font-semibold text-slate-700">Budget</span>
            <span className="flex items-center gap-1">
              {canPlan && <button type="button" onClick={() => onEdit(row)} aria-label={`Change ${row.name} budget`} className="h-7 rounded-md px-2 text-[11px] font-semibold text-slate-500 hover:bg-slate-100 hover:text-slate-900">{row.planned ? 'Edit' : 'Set'}</button>}
              <span className="font-mono font-semibold tabular-nums text-slate-900">{formatBdt(row.planned)}</span>
            </span>
          </div>
          {added > 0 && <p className="mt-1 flex justify-between gap-3 text-[11px] text-brand-700"><span>Added on approval</span><span className="font-mono tabular-nums">+{formatBdt(added)}</span></p>}
        </div>

        <ul className="mt-3 space-y-2 border-t border-dashed border-slate-300 pt-3 text-xs">
          {shown.map((item) => (
            <li key={item.id} className="grid grid-cols-[3.25rem_minmax(0,1fr)_auto] items-baseline gap-2">
              <span className="font-mono text-[11px] text-slate-400">{dayMonth(item.date)}</span>
              <Description item={item} onOpenPhoto={onOpenPhoto} />
              <span className="font-mono tabular-nums text-slate-900">{Number(item.amount || 0).toLocaleString('en-US')}</span>
            </li>
          ))}
          {!items.length && <li className="py-1 text-center text-slate-400">No payments yet</li>}
          {items.length > SHOWN && (
            <li className="text-center">
              <button type="button" onClick={() => setShowAll((value) => !value)} className="h-7 rounded-md px-2 text-[11px] font-semibold text-slate-500 hover:bg-slate-100 hover:text-slate-900">{showAll ? 'Show less' : `${items.length - SHOWN} more`}</button>
            </li>
          )}
        </ul>

        <div className="mt-3 space-y-1 border-t border-dashed border-slate-300 pt-3 text-xs">
          <p className="flex justify-between gap-3 text-[13px] font-semibold text-slate-900"><span>Spent</span><span className="font-mono tabular-nums">{formatBdt(row.actual)}</span></p>
          <p className={cn('flex justify-between gap-3', over ? 'font-semibold text-rose-700' : 'text-slate-500')}><span>{over ? 'Over' : 'Left'}</span><span className="font-mono tabular-nums">{formatBdt(Math.abs(row.remaining))}</span></p>
        </div>
      </div>
    </article>
  )
}
