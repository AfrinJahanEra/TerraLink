import { LoaderCircle } from 'lucide-react'
import { useState } from 'react'
import { CLEANUP_VERDICT, analyzePhoto, decideCleanup, loadCleanupModel } from '@/features/tasks/services/cleanupAi'
import { getPhoto } from '@/shared/services/photoStore'
import { cn } from '@/shared/utils/cn'
import { distanceMeters } from '@/shared/utils/geo'
import { taskButton } from './taskStyles'

// Results survive closing and reopening the task panel during the session.
const results = new Map()

const DOT = { green: 'bg-green-600', amber: 'bg-amber-500', rose: 'bg-rose-600' }

const percent = (value) => `${Math.round(value * 100)}%`
const megabytes = (bytes) => (bytes / 1_048_576).toFixed(0)
const away = (meters) => (meters >= 1000 ? `${(meters / 1000).toFixed(1)} km` : `${meters} m`)

/**
 * Compares the report photo with the photos of the finished work using a vision model on this device, so the manager
 * sees whether the waste is gone before deciding. `onResult` receives the verdict so it is saved with the review.
 */
export function AiCleanupCheck({ report, submission, onResult }) {
  const beforeId = report?.photos?.[0]?.id ?? null
  const afterIds = (submission?.photos ?? []).map((photo) => photo.id)
  const [run, setRun] = useState(() => results.get(submission?.id) ?? { status: 'idle' })
  const location = submission?.location
  const target = report ? [report.latitude, report.longitude] : null
  const distance = location && target ? Math.round(distanceMeters([location.latitude, location.longitude], target)) : null

  async function start() {
    setRun({ status: 'running', step: 'model', download: null })
    const update = (changes) => setRun((current) => ({ ...current, ...changes }))
    try {
      await loadCleanupModel((download) => update({ download }))
      update({ step: 'photos' })
      const before = []
      if (beforeId) {
        const blob = await getPhoto(beforeId)
        if (blob) before.push(await analyzePhoto(blob))
      }
      const after = []
      for (const id of afterIds) {
        const blob = await getPhoto(id)
        if (blob) after.push({ id, ...(await analyzePhoto(blob)) })
      }
      if (!after.length) throw new Error('The photos are not available in this browser.')
      const decision = { ...decideCleanup(before, after), before: before[0] ?? null, after, distance }
      const done = { status: 'done', decision }
      results.set(submission.id, done)
      setRun(done)
      onResult?.(decision)
    } catch (error) {
      setRun({ status: 'error', message: error instanceof Error ? error.message : 'The AI check could not run.' })
    }
  }

  if (run.status === 'idle') {
    return afterIds.length ? <button type="button" onClick={start} className={taskButton('secondary')}>Check photos with AI</button> : null
  }

  if (run.status === 'running') {
    const loading = run.step === 'model' && run.download?.total > 0
    return (
      <div className="space-y-1.5">
        <p className="flex items-center gap-2 text-xs text-slate-600">
          <LoaderCircle size={14} className="animate-spin text-slate-500" />
          {run.step === 'model' ? `Loading AI${loading ? ` · ${megabytes(run.download.loaded)} of ${megabytes(run.download.total)} MB` : '…'}` : 'Comparing the photos…'}
        </p>
        {loading && <div className="h-1 overflow-hidden rounded-full bg-slate-100"><div className="h-full rounded-full bg-brand-600 transition-all" style={{ width: `${Math.round((run.download.loaded / run.download.total) * 100)}%` }} /></div>}
      </div>
    )
  }

  if (run.status === 'error') {
    return <p className="text-xs text-rose-700">{run.message} <button type="button" onClick={start} className="font-semibold underline underline-offset-2">Try again</button></p>
  }

  const { decision } = run
  const verdict = CLEANUP_VERDICT[decision.verdict]
  const far = decision.distance > 150
  return (
    <div className="rounded-lg bg-slate-50 px-3 py-2.5 text-xs">
      <p className="flex items-center gap-2">
        <span aria-hidden="true" className={cn('size-2 shrink-0 rounded-full', DOT[verdict.tone])} />
        <strong className="font-semibold text-slate-900">AI: {verdict.label}</strong>
        <span className="text-slate-500">{percent(decision.confidence)} sure</span>
        <button type="button" onClick={start} className="ml-auto text-[11px] font-semibold text-slate-500 hover:text-slate-900">Check again</button>
      </p>
      <p className="mt-1 text-slate-600">
        {decision.beforeWaste !== null ? `Waste ${percent(decision.beforeWaste)} → ${percent(decision.afterWaste)}` : `Waste ${percent(decision.afterWaste)}`}
        {decision.distance !== null && decision.distance !== undefined && <span className={far ? 'font-medium text-amber-700' : ''}> · sent {away(decision.distance)} from the report spot</span>}
      </p>
    </div>
  )
}
