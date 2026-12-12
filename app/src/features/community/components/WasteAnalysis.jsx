import { useState } from 'react'
import { SEVERITY } from '@/domain/waste'
import { getWastePdf, wastePdfFilename } from '@/features/community/services/wastePdf'
import { downloadBlob } from '@/shared/services/download'
import { PhotoImage } from '@/shared/components/PhotoImage'

/** The AI waste check saved with a report: the photos it marked, what it found, and its PDF. */
export function WasteAnalysis({ report, siteName, onOpenPhoto }) {
  const analysis = report.aiAnalysis
  const [state, setState] = useState({ busy: false, error: '' })
  const evidence = analysis.photos
    .filter((photo) => photo.annotatedPhotoId || (photo.hasWaste && photo.photoId))
    .map((photo) => ({ ...photo, displayPhotoId: photo.annotatedPhotoId ?? photo.photoId }))

  async function download() {
    setState({ busy: true, error: '' })
    try {
      downloadBlob(await getWastePdf(report, siteName), wastePdfFilename(report))
      setState({ busy: false, error: '' })
    } catch {
      setState({ busy: false, error: 'The PDF could not be created. Please try again.' })
    }
  }

  return (
    <section aria-label="AI waste check" className="mt-4 rounded-lg bg-slate-50 p-3">
      <p className="text-xs font-semibold text-slate-900">
        AI found waste
        <span className="font-normal text-slate-500"> · {[analysis.severity && `${SEVERITY[analysis.severity].label} severity`, `${Math.round(analysis.confidence * 100)}% sure`].filter(Boolean).join(' · ')}</span>
      </p>
      {evidence.length > 0 && (
        <div className="mt-2 grid grid-cols-3 gap-2">
          {evidence.map((photo) => (
            <div key={photo.displayPhotoId} className="aspect-[4/3] overflow-hidden rounded-md bg-slate-100">
              <PhotoImage photoId={photo.displayPhotoId} alt={`${photo.annotatedPhotoId ? 'AI-marked' : 'AI-verified'} ${photo.name}`} onClick={onOpenPhoto} />
            </div>
          ))}
        </div>
      )}
      <p className="mt-2 text-xs leading-5 text-slate-600">{analysis.summary}</p>
      {analysis.recommendation && <p className="mt-1 text-xs leading-5 text-slate-600"><span className="font-semibold text-slate-800">Suggested: </span>{analysis.recommendation}</p>}
      <button type="button" onClick={download} disabled={state.busy} className="mt-2 text-xs font-semibold text-slate-700 underline-offset-2 hover:text-slate-950 hover:underline disabled:opacity-60">{state.busy ? 'Preparing the PDF…' : 'Download AI report (PDF)'}</button>
      {state.error && <p role="alert" className="mt-1 text-[11px] font-medium text-rose-600">{state.error}</p>}
    </section>
  )
}
