import { REPORT_CATEGORIES, REPORT_STATUS } from '@/domain/reports'
import { cn } from '@/shared/utils/cn'
import { formatShortDate } from '@/shared/utils/dates'
import { Badge } from '@/shared/components/Badge'
import { PhotoImage } from '@/shared/components/PhotoImage'

export function ReportThumb({ report, className = 'size-16' }) {
  const Icon = REPORT_CATEGORIES[report.category].icon
  return (
    <span className={cn('relative block shrink-0 overflow-hidden rounded-lg bg-slate-100', className)}>
      {report.photos[0]
        ? <PhotoImage photoId={report.photos[0].id} alt={`Evidence for ${report.id}`} />
        : <span className="grid size-full place-items-center text-slate-400" title="Sample record without a photo"><Icon size={18} /></span>}
    </span>
  )
}

/** One line in a list of reports: what, its status, a line of the description, and where and when. */
export function ReportCard({ report, siteName, active = false, onSelect }) {
  const category = REPORT_CATEGORIES[report.category]
  const status = REPORT_STATUS[report.status]
  const followers = report.followers?.length ?? 0
  const extra = [
    report.aiAnalysis?.hasWaste && 'AI found waste',
    report.resolved && 'Resolved',
    report.possibleDuplicateOf && report.status !== 'rejected' && 'Possible duplicate',
    followers > 0 && `${followers} more ${followers === 1 ? 'resident' : 'residents'}`,
  ].filter(Boolean)
  return (
    <button
      type="button"
      onClick={() => onSelect(report.id)}
      aria-current={active ? 'true' : undefined}
      className={cn('block w-full px-4 py-3 text-left transition hover:bg-slate-50', active && 'bg-slate-50 shadow-[inset_3px_0_0_var(--color-brand-700)]')}
    >
      <span className="flex items-center justify-between gap-3">
        <span className="truncate text-[13px] font-semibold text-slate-900">{category.label}</span>
        <Badge tone={status.tone} className="shrink-0 px-2 py-0.5 text-[10px]">{status.label}</Badge>
      </span>
      <span className="mt-0.5 block truncate text-xs text-slate-500">{report.description}</span>
      <span className="mt-1 block text-[11px] text-slate-400">{[siteName ?? 'Other place', formatShortDate(report.observedAt), ...extra].join(' · ')}</span>
    </button>
  )
}
