import { reportDescriptions } from '@/domain/duplicates'
import { cn } from '@/shared/utils/cn'
import { formatShortDate } from '@/shared/utils/dates'

/** "Karim · 01712345678": who wrote a description, for reviewers. */
function personOf(who) {
  if (!who) return ''
  return [who.name || 'Anonymous', who.contact, who.email].filter(Boolean).join(' · ')
}

/**
 * What was seen. With other residents on the report (they added a photo, or their report was merged into it), every
 * description is listed one below another, numbered, oldest first, with its date; reviewers also see who wrote each.
 */
export function ReportDescriptions({ report, showPrivate = false, className }) {
  const items = reportDescriptions(report)
  if (items.length === 1) return <p className={cn('text-sm leading-6 text-slate-700', className)}>{report.description}</p>
  return (
    <ol aria-label="Descriptions" className={cn('space-y-3', className)}>
      {items.map((item, index) => (
        <li key={`${index}-${item.at}`} className="flex gap-2.5">
          <span aria-hidden="true" className="mt-0.5 grid size-5 shrink-0 place-items-center rounded-full bg-brand-50 text-[11px] font-semibold text-brand-700">{index + 1}</span>
          <div className="min-w-0">
            <p className="text-sm leading-6 text-slate-700">{item.description || <span className="text-slate-400">Photo only</span>}</p>
            <p className="text-[11px] text-slate-400">{[item.at && formatShortDate(item.at), showPrivate && personOf(item.who)].filter(Boolean).join(' · ')}</p>
          </div>
        </li>
      ))}
    </ol>
  )
}
