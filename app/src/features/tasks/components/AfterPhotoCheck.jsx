import { NOT_CLEARED } from '@/features/tasks/services/cleanupAi'
import { cn } from '@/shared/utils/cn'

const percent = (value) => `${Math.round(value * 100)}%`

/**
 * The AI's word on each photo of the finished work, as soon as it is added: a scan while the model reads it, then clean or not.
 * `checks` maps a photo's preview URL to { status: 'checking' | 'done' | 'error', waste }.
 */
export function AfterPhotoCheck({ photos, checks, download }) {
  if (!photos.length) return null
  const loading = download?.total > 0 && download.loaded < download.total
  return (
    <div className="mt-3 space-y-2">
      {loading && (
        <div>
          <p className="text-[11px] text-slate-500">Loading AI · {Math.round(download.loaded / 1_048_576)} of {Math.round(download.total / 1_048_576)} MB</p>
          <div className="mt-1 h-1 overflow-hidden rounded-full bg-slate-200"><div className="h-full rounded-full bg-brand-600 transition-all" style={{ width: `${Math.round((download.loaded / download.total) * 100)}%` }} /></div>
        </div>
      )}
      <ul className="space-y-1.5">
        {photos.map((photo, index) => {
          const check = checks[photo.url] ?? { status: 'checking' }
          const dirty = check.status === 'done' && check.waste >= NOT_CLEARED
          return (
            <li key={photo.url} className="flex items-center gap-2.5 text-xs">
              <span className="relative h-9 w-12 shrink-0 overflow-hidden rounded-md bg-slate-900">
                <img src={photo.url} alt={`Photo ${index + 1}`} className="size-full object-cover" />
                {check.status === 'checking' && <><span className="waste-scan-grid absolute inset-0 bg-slate-950/20" /><span className="waste-scan-line" /></>}
              </span>
              <span className={cn(check.status === 'done' ? (dirty ? 'font-semibold text-rose-700' : 'font-semibold text-green-700') : 'text-slate-500')}>
                {check.status === 'checking' && 'AI checking…'}
                {check.status === 'error' && 'AI could not check this photo'}
                {check.status === 'done' && (dirty ? `AI: waste still visible (${percent(check.waste)})` : 'AI: clean')}
              </span>
            </li>
          )
        })}
      </ul>
    </div>
  )
}
