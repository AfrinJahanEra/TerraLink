import { GitMerge, LoaderCircle } from 'lucide-react'
import { useState } from 'react'
import { summarizeAnalyses } from '@/features/community/services/wasteDetection'
import { apiMode } from '@/shared/services/api'
import { Button } from '@/shared/components/Button'
import { distanceMeters } from '@/shared/utils/geo'
import { useApp } from '@/store/useApp'

const isOpen = (report) => Boolean(report) && !report.mergedInto && !report.resolved && report.status !== 'rejected'

/** Locally the photo check lives on the report, so the two reports' checks are put together; the server does its own. */
function combinedAnalysis(parent, child) {
  if (apiMode || !(parent.aiAnalysis || child.aiAnalysis)) return undefined
  return { ...summarizeAnalyses([...(parent.aiAnalysis?.photos ?? []), ...(child.aiAnalysis?.photos ?? [])]), pdfId: `ai-report-${Date.now()}` }
}

/**
 * For the manager, under a report: the open report close by that the resident said is a different problem, with a Merge button.
 * The other residents on a report are listed with their descriptions (ReportDetail).
 */
export function ReportDuplicates({ report, reports, canMerge, onOpen, onMerged }) {
  const { mergeReport } = useApp()
  const [confirming, setConfirming] = useState(false)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const other = reports.find((item) => item.id === report.possibleDuplicateOf)
  const hint = isOpen(report) && isOpen(other)
  if (!hint) return null
  const metres = Math.round(distanceMeters([report.latitude, report.longitude], [other.latitude, other.longitude]))

  async function merge() {
    setBusy(true)
    setError('')
    try {
      await mergeReport(report.id, other.id, { aiAnalysis: combinedAnalysis(other, report) })
      onMerged(report.id, other.id)
    } catch (failure) {
      setError(failure instanceof Error ? failure.message : 'The reports could not be merged. Please try again.')
      setBusy(false)
    }
  }

  return (
    <section aria-label="Possible duplicate" className="mt-5 rounded-lg border border-brand-100 bg-brand-50/60 p-3">
      <p className="flex items-center gap-1.5 text-xs font-semibold text-slate-800">
        <GitMerge size={14} className="shrink-0 text-brand-700" />Possible duplicate of
        <button type="button" onClick={() => onOpen(other.id)} className="font-semibold text-brand-700 underline-offset-2 hover:underline">{other.id}</button>
      </p>
      <p className="mt-0.5 text-xs text-slate-600">{metres} m away. The resident said it is a different problem.</p>
      {canMerge && (confirming ? (
        <div className="mt-2.5 flex flex-wrap items-center gap-2">
          <Button type="button" onClick={merge} disabled={busy} className="h-9 text-xs">
            {busy && <LoaderCircle size={14} className="animate-spin" />}Merge into {other.id}
          </Button>
          <Button type="button" variant="ghost" onClick={() => setConfirming(false)} disabled={busy} className="h-9 text-xs">Cancel</Button>
          <span className="basis-full text-[11px] text-slate-500">Photos, description and followers move to {other.id}. This report closes.</span>
        </div>
      ) : (
        <Button type="button" variant="secondary" onClick={() => setConfirming(true)} className="mt-2.5 h-9 text-xs">
          <GitMerge size={14} />Merge
        </Button>
      ))}
      {error && <p role="alert" className="mt-2 text-xs font-medium text-rose-600">{error}</p>}
    </section>
  )
}
