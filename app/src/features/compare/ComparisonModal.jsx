import { Download, LoaderCircle, X } from 'lucide-react'
import { useEffect, useRef, useState } from 'react'
import { SITE_STATUS } from '@/domain/status'
import { resolveComparisonDates } from '@/features/compare/hooks/comparisonDates'
import { useComparison } from '@/features/compare/hooks/useComparison'
import { Badge } from '@/shared/components/Badge'
import { Button } from '@/shared/components/Button'
import { SatelliteComparison } from '@/features/compare/components/SatelliteComparison'

/** The full satellite comparison of one water body, as a floating page over the page behind it. */
export function ComparisonModal({ site, onClose }) {
  // The dates the lake's own page shows (its saved measurement), not the same two for every lake, so the two never disagree.
  const [dates, setDates] = useState(() => resolveComparisonDates(site, null))
  const comparison = useComparison(site, dates)
  const { result, siteReport } = comparison
  const status = SITE_STATUS[site.status]
  const closeRef = useRef(null)

  // Esc closes it and the page behind stays still. A window opened from inside it, such as a waste hotspot, closes first.
  useEffect(() => {
    closeRef.current?.focus()
    const onKeyDown = (event) => {
      if (event.key === 'Escape' && document.querySelectorAll('[role="dialog"][aria-modal="true"]').length === 1) onClose()
    }
    window.addEventListener('keydown', onKeyDown)
    const overflow = document.body.style.overflow
    document.body.style.overflow = 'hidden'
    return () => { window.removeEventListener('keydown', onKeyDown); document.body.style.overflow = overflow }
  }, [onClose])

  return (
    <div className="fixed inset-0 z-[1150] flex items-center justify-center bg-slate-950/50 sm:p-5" onMouseDown={(event) => { if (event.target === event.currentTarget) onClose() }}>
      <section role="dialog" aria-modal="true" aria-labelledby="comparison-title" className="flex h-full w-full max-w-6xl animate-fade-in flex-col overflow-hidden bg-slate-50 shadow-pop sm:rounded-2xl">
        <header className="flex shrink-0 items-center gap-3 border-b border-slate-200 bg-white px-4 py-3 sm:px-5">
          <div className="min-w-0 flex-1">
            <div className="flex min-w-0 items-center gap-2"><h2 id="comparison-title" className="truncate text-base font-semibold text-slate-950">{site.name}</h2><Badge tone={status.tone}>{status.label}</Badge></div>
            <p className="mt-0.5 truncate text-xs text-slate-500">{site.location} · {site.area} mapped</p>
          </div>
          {result && (
            <Button type="button" variant="secondary" onClick={siteReport.downloadPdf} disabled={siteReport.pdf.busy} aria-label="Site report PDF" className="h-9 shrink-0 px-3">
              {siteReport.pdf.busy ? <LoaderCircle size={15} className="animate-spin" /> : <Download size={15} />}<span className="hidden sm:inline">Site report PDF</span>
            </Button>
          )}
          <button ref={closeRef} type="button" onClick={onClose} aria-label="Close" className="grid size-9 shrink-0 place-items-center rounded-lg text-slate-500 hover:bg-slate-100 hover:text-slate-900"><X size={18} /></button>
        </header>
        <SatelliteComparison site={site} comparison={comparison} dates={dates} onDatesChange={setDates} fill />
      </section>
    </div>
  )
}
