import { useState } from 'react'
import { formatDateTime, formatShortDate } from '@/shared/utils/dates'
import { Lightbox } from '@/shared/components/Lightbox'
import { PhotoImage } from '@/shared/components/PhotoImage'
import { TaskSection } from './TaskSection'

const firstName = (name) => name?.split(' ')[0] ?? ''

/** A large first photo with its label on it, and any others as small thumbnails underneath. */
function Photos({ photos, label, alt, onOpen }) {
  const [first, ...more] = photos
  return (
    <div className="min-w-0">
      <div className="relative aspect-[4/3] overflow-hidden rounded-lg bg-slate-100">
        <PhotoImage photoId={first.id} alt={`${alt} 1`} onClick={onOpen} />
        {label && <span className="pointer-events-none absolute left-2 top-2 rounded-full bg-slate-950/60 px-2 py-0.5 text-[10px] font-semibold text-white">{label}</span>}
      </div>
      {more.length > 0 && (
        <div className="mt-1.5 grid grid-cols-4 gap-1.5">
          {more.map((photo, index) => <div key={photo.id} className="aspect-square overflow-hidden rounded-md bg-slate-100"><PhotoImage photoId={photo.id} alt={`${alt} ${index + 2}`} onClick={onOpen} /></div>)}
        </div>
      )}
    </div>
  )
}

/**
 * The report photo (see `beforeReportFor`) beside the photos of the finished work, and what the coordinator wrote.
 * Before anything is sent it shows only the report photo. `detailed` adds earlier submissions for the manager.
 */
export function TaskEvidence({ task, report, detailed = false }) {
  const [lightbox, setLightbox] = useState('')
  const submissions = task.submissions ?? []
  const latest = submissions.at(-1) ?? null
  const reportPhotos = report?.photos ?? []
  const afterPhotos = latest?.photos ?? []
  if (!latest && !reportPhotos.length) return null
  const shown = detailed ? submissions.slice().reverse() : latest ? [latest] : []
  // Only photos that exist get a tile; before and after sit side by side when there are both.
  const columns = [
    reportPhotos.length > 0 && { key: 'before', photos: reportPhotos, label: latest ? 'Before' : null, alt: 'Report photo' },
    afterPhotos.length > 0 && { key: 'after', photos: afterPhotos, label: reportPhotos.length ? 'After' : null, alt: 'Photo of the finished work' },
  ].filter(Boolean)

  return (
    <TaskSection title={latest ? 'Work done' : 'Report photo'}>
      {columns.length > 0 && (
        <div className={columns.length === 2 ? 'grid grid-cols-2 gap-3' : 'max-w-xs'}>
          {columns.map((column) => <Photos key={column.key} photos={column.photos} label={column.label} alt={column.alt} onOpen={setLightbox} />)}
        </div>
      )}
      {report && reportPhotos.length > 0 && <p className="mt-1.5 text-[11px] text-slate-400">{report.id} · {formatShortDate(report.observedAt)}</p>}

      {shown.map((item, index) => (
        <div key={item.id} className={columns.length || index > 0 ? 'mt-4' : ''}>
          <p className="text-xs leading-5 text-slate-700">{item.summary}</p>
          {item.followUp && <p className="mt-1 text-xs leading-5 text-slate-500">Still to do: {item.followUp}</p>}
          <p className="mt-1 text-[11px] text-slate-400">
            {firstName(item.submittedBy)} · {formatDateTime(item.submittedAt)}
            {index > 0 && ' · earlier'}
            {detailed && item.expensesStatus !== 'recorded' && ' · more expenses to come'}
          </p>
        </div>
      ))}
      {lightbox && <Lightbox url={lightbox} onClose={() => setLightbox('')} />}
    </TaskSection>
  )
}
