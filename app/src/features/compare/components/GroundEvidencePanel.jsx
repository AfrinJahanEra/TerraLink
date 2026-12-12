import { useState } from 'react'
import { referenceCredit } from '@/data/referencePhotos'
import { usePhoto } from '@/shared/hooks/usePhoto'
import { cn } from '@/shared/utils/cn'
import { formatShortDate } from '@/shared/utils/dates'
import { Lightbox } from '@/shared/components/Lightbox'

const DOT = { ok: 'bg-emerald-500', warn: 'bg-amber-500', info: 'bg-slate-400' }

function Photo({ label, url, alt, caption, empty, onOpen }) {
  return (
    <figure className="min-w-0">
      <div className="relative aspect-[4/3] overflow-hidden rounded-lg bg-slate-100 ring-1 ring-slate-200">
        {url
          ? <button type="button" onClick={() => onOpen(url)} className="block size-full" aria-label={`Open ${alt}`}><img src={url} alt={alt} className="size-full object-cover" /></button>
          : <div className="grid size-full place-items-center px-3 text-center text-[11px] text-slate-500">{empty}</div>}
        <span className="pointer-events-none absolute left-2 top-2 rounded-full bg-slate-950/70 px-2 py-0.5 text-[10px] font-semibold text-white">{label}</span>
      </div>
      <figcaption className="mt-1.5 text-[11px] leading-4 text-slate-500">{caption}</figcaption>
    </figure>
  )
}

/** What the comparison means in plain words, with a clean "before" photo next to the latest AI-marked waste photo. */
export function GroundEvidencePanel({ site, earlier, report }) {
  const { wasteReport, reference, summary } = report
  const [lightbox, setLightbox] = useState('')
  const marked = wasteReport?.aiAnalysis.photos.find((photo) => photo.annotatedPhotoId)
    ?? wasteReport?.aiAnalysis.photos.find((photo) => photo.hasWaste && photo.photoId)
  const after = usePhoto(marked?.annotatedPhotoId ?? marked?.photoId)
  const uploadedBefore = usePhoto(reference?.photoId)
  const satelliteBefore = usePhoto(reference ? null : earlier.imageKeys?.rgb)
  const beforeUrl = reference?.url ?? (reference?.photoId ? uploadedBefore.url : satelliteBefore.url)

  return (
    <div className="space-y-4">
      <div>
        <h3 className="text-sm font-semibold text-slate-950">{summary.headline}</h3>
        <p className="mt-1 text-xs leading-5 text-slate-600">{summary.conclusion}</p>
      </div>
      <p className="rounded-lg bg-slate-50 px-3 py-2.5 text-xs leading-5 text-slate-700"><span className="font-semibold text-slate-900">Next step: </span>{summary.nextStep}</p>

      <div className="grid grid-cols-2 gap-3">
        <Photo
          label="Before"
          url={beforeUrl}
          alt={`${site.name} before`}
          caption={reference?.photoId ? `Uploaded by ${reference.uploadedBy}` : reference ? <a href={reference.source} target="_blank" rel="noreferrer" className="underline underline-offset-2 hover:text-slate-800">{referenceCredit(reference)}</a> : 'Earlier satellite image'}
          empty="No photo on file"
          onOpen={setLightbox}
        />
        <Photo
          label={marked?.annotatedPhotoId ? 'Waste marked' : 'Waste verified'}
          url={after.url}
          alt={`${site.name} with waste ${marked?.annotatedPhotoId ? 'marked' : 'verified'} by AI`}
          caption={wasteReport ? `${wasteReport.id}, ${formatShortDate(wasteReport.observedAt)}` : 'No report with waste yet'}
          empty={wasteReport ? 'Photo not available' : 'No waste reported'}
          onOpen={setLightbox}
        />
      </div>

      <ul className="space-y-3 border-t border-slate-100 pt-4">
        {summary.points.map((point) => (
          <li key={point.title} className="flex gap-2.5">
            <span aria-hidden="true" className={cn('mt-1.5 size-1.5 shrink-0 rounded-full', DOT[point.tone])} />
            <div><p className="text-xs font-semibold text-slate-800">{point.title}</p><p className="mt-0.5 text-xs leading-5 text-slate-600">{point.text}</p></div>
          </li>
        ))}
      </ul>
      {lightbox && <Lightbox url={lightbox} onClose={() => setLightbox('')} />}
    </div>
  )
}
