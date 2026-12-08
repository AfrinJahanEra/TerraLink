import { useState } from 'react'
import { TASK_RESOLUTION } from '@/domain/expenses'
import { CLEANUP_VERDICT } from '@/features/tasks/services/cleanupAi'
import { cn } from '@/shared/utils/cn'
import { formatDateTime } from '@/shared/utils/dates'
import { Badge } from '@/shared/components/Badge'
import { capsule } from '@/shared/components/capsule'
import { AiCleanupCheck } from './AiCleanupCheck'
import { TaskSection } from './TaskSection'
import { taskButton, taskField } from './taskStyles'

// The AI's verdict picks the matching result; the manager can change it.
const OUTCOME_FOR_VERDICT = { cleared: 'resolved', partly_cleared: 'partial', not_cleared: 'not_resolved' }

/** The manager's decision on finished work, or the recorded result once the task is signed off. */
export function CompletionReview({ task, report, isManager, onReview }) {
  const [outcome, setOutcome] = useState('resolved')
  const [note, setNote] = useState('')
  const [error, setError] = useState('')
  const [aiCheck, setAiCheck] = useState(null)

  if (task.status === 'completed' && task.resolution) {
    const resolution = TASK_RESOLUTION[task.resolution.outcome]
    const ai = task.resolution.aiCheck
    return (
      <TaskSection title="Result">
        <Badge tone={resolution.tone}>{resolution.label}</Badge>
        {task.resolution.note && <p className="mt-2 text-xs leading-5 text-slate-700">{task.resolution.note}</p>}
        <p className="mt-1.5 text-[11px] text-slate-400">
          Signed off by {task.resolution.by} · {formatDateTime(task.resolution.at)}
          {ai && ` · AI: ${CLEANUP_VERDICT[ai.verdict]?.label} (${Math.round(ai.confidence * 100)}%)`}
        </p>
      </TaskSection>
    )
  }

  if (task.status !== 'awaiting_verification' || !isManager) return null

  function decide(decision) {
    if (decision === 'returned' && note.trim().length < 5) return setError('Add a note to send it back.')
    try {
      onReview({ decision, outcome, note, aiCheck })
      setNote('')
    } catch (failure) {
      setError(failure instanceof Error ? failure.message : 'The review could not be saved.')
    }
  }

  return (
    <TaskSection title="Review">
      <AiCleanupCheck
        report={report}
        submission={task.submissions?.at(-1)}
        onResult={(result) => {
          setAiCheck({ verdict: result.verdict, confidence: result.confidence, beforeWaste: result.beforeWaste, afterWaste: result.afterWaste, reduction: result.reduction, distance: result.distance ?? null, model: result.model, checkedAt: result.checkedAt })
          setOutcome(OUTCOME_FOR_VERDICT[result.verdict])
        }}
      />

      <div role="radiogroup" aria-label="Result" className="mt-4 flex flex-wrap gap-1">
        {Object.entries(TASK_RESOLUTION).map(([id, item]) => (
          <label key={id} className={cn(capsule(outcome === id, 'sm'), 'cursor-pointer has-[:focus-visible]:ring-2 has-[:focus-visible]:ring-brand-400')}>
            <input type="radio" name={`outcome-${task.id}`} checked={outcome === id} onChange={() => setOutcome(id)} className="sr-only" />
            {item.label}
          </label>
        ))}
      </div>

      <label className="mt-3 block">
        <span className="sr-only">Review note</span>
        <textarea value={note} onChange={(event) => { setNote(event.target.value); setError('') }} rows={2} placeholder="Note" className={cn(taskField, 'resize-none py-2.5 leading-5')} />
      </label>
      {error && <p role="alert" className="mt-1 text-[11px] font-medium text-rose-600">{error}</p>}

      <div className="mt-3 flex flex-wrap gap-2">
        <button type="button" onClick={() => decide('approved')} className={taskButton('primary')}>Approve</button>
        <button type="button" onClick={() => decide('returned')} className={taskButton('secondary')}>Send back</button>
      </div>
    </TaskSection>
  )
}
