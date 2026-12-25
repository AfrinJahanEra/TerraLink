import { isAssignedTo } from '@/domain/tasks'
import { Children, useRef, useState } from 'react'
import { can } from '@/domain/access'
import { isTaskClosed } from '@/domain/status'
import { NOT_CLEARED, analyzePhoto, loadCleanupModel } from '@/features/tasks/services/cleanupAi'
import { storePhotos } from '@/shared/services/photoStore'
import { cn } from '@/shared/utils/cn'
import { todayInDhaka } from '@/shared/utils/dates'
import { PhotoPicker } from '@/shared/components/PhotoPicker'
import { AfterPhotoCheck } from './AfterPhotoCheck'
import { taskButton, taskField, taskLabel } from './taskStyles'

const firstName = (name) => name?.split(' ')[0] ?? ''

function ReasonForm({ confirmLabel, backLabel = 'Cancel', danger = false, onConfirm, onCancel }) {
  const [reason, setReason] = useState('')
  const [error, setError] = useState('')
  function submit(event) {
    event.preventDefault()
    if (reason.trim().length < 5) return setError('Add a short reason.')
    onConfirm(reason.trim())
  }
  return (
    <form onSubmit={submit} className="space-y-3 rounded-xl bg-slate-50 p-4">
      <label className="block">
        <span className={taskLabel}>Reason</span>
        <textarea value={reason} onChange={(event) => { setReason(event.target.value); setError('') }} rows={2} autoFocus className={cn(taskField, 'resize-none py-2.5 leading-5')} />
        {error && <span role="alert" className="mt-1 block text-[11px] font-medium text-rose-600">{error}</span>}
      </label>
      <div className="flex flex-wrap gap-2">
        <button type="submit" className={taskButton(danger ? 'dangerSolid' : 'primary')}>{confirmLabel}</button>
        <button type="button" onClick={onCancel} className={taskButton('quiet')}>{backLabel}</button>
      </div>
    </form>
  )
}

/** Where the coordinator is when they submit, for the manager's location check. Null when the browser cannot tell. */
function currentLocation() {
  return new Promise((resolve) => {
    if (!navigator.geolocation) return resolve(null)
    navigator.geolocation.getCurrentPosition(
      (position) => resolve({ latitude: position.coords.latitude, longitude: position.coords.longitude, accuracy: Math.round(position.coords.accuracy) }),
      () => resolve(null),
      { enableHighAccuracy: true, timeout: 8000, maximumAge: 60000 },
    )
  })
}

function CompletionForm({ onSubmit, onCancel }) {
  const [photos, setPhotos] = useState([])
  const [completedOn, setCompletedOn] = useState(todayInDhaka())
  const [summary, setSummary] = useState('')
  const [expensesStatus, setExpensesStatus] = useState('recorded')
  const [followUp, setFollowUp] = useState('')
  const [errors, setErrors] = useState({})
  const [saving, setSaving] = useState(false)
  const [failure, setFailure] = useState('')
  // The AI's verdict on each after-photo, keyed by its preview URL. Photos are checked one at a time as they are added.
  const [checks, setChecks] = useState({})
  const [download, setDownload] = useState(null)
  const queue = useRef(Promise.resolve())

  function changePhotos(next) {
    setPhotos(next)
    setErrors((current) => ({ ...current, photos: undefined }))
    next.filter((photo) => !checks[photo.url]).forEach((photo) => {
      setChecks((current) => ({ ...current, [photo.url]: { status: 'checking' } }))
      queue.current = queue.current.then(async () => {
        try {
          await loadCleanupModel(setDownload)
          const result = await analyzePhoto(photo.file)
          setChecks((current) => ({ ...current, [photo.url]: { status: 'done', ...result } }))
        } catch {
          setChecks((current) => ({ ...current, [photo.url]: { status: 'error' } }))
        }
      })
    })
  }

  const photoChecks = photos.map((photo) => checks[photo.url] ?? { status: 'checking' })
  const checking = photoChecks.some((check) => check.status === 'checking')
  // Work the AI still sees waste in cannot be sent; the coordinator finishes the cleanup and replaces the photo.
  const dirty = photoChecks.some((check) => check.status === 'done' && check.waste >= NOT_CLEARED)

  async function submit(event) {
    event.preventDefault()
    if (checking || dirty) return
    const found = {}
    if (!photos.length) found.photos = 'Add at least one photo.'
    if (summary.trim().length < 10) found.summary = 'Say what was done.'
    if (!completedOn || completedOn > todayInDhaka()) found.completedOn = 'Choose a day up to today.'
    setErrors(found)
    if (Object.keys(found).length) return
    setSaving(true)
    setFailure('')
    try {
      const [stored, location] = await Promise.all([storePhotos(photos.map((item) => item.file), 'completion'), currentLocation()])
      const aiPrecheck = photoChecks.map((check, index) => ({ name: photos[index].file.name, status: check.status, waste: check.waste ?? null }))
      const worked = await onSubmit({ photos: stored, completedOn, summary: summary.trim(), expensesStatus, followUp: followUp.trim(), location, aiPrecheck })
      if (worked === false) setSaving(false)
    } catch (error) {
      setFailure(error instanceof Error ? error.message : 'The photos could not be saved.')
      setSaving(false)
    }
  }

  return (
    <form onSubmit={submit} noValidate className="space-y-4 rounded-xl bg-slate-50 p-4">
      <div>
        <span className={taskLabel}>Photos of the finished work</span>
        <PhotoPicker photos={photos} onChange={changePhotos} error={errors.photos} hint="" />
        <AfterPhotoCheck photos={photos} checks={checks} download={download} />
      </div>
      <label className="block">
        <span className={taskLabel}>What was done</span>
        <textarea value={summary} onChange={(event) => setSummary(event.target.value)} rows={3} className={cn(taskField, 'resize-none py-2.5 leading-5')} />
        {errors.summary && <span role="alert" className="mt-1 block text-[11px] font-medium text-rose-600">{errors.summary}</span>}
      </label>
      <div className="grid gap-4 sm:grid-cols-2">
        <label className="block">
          <span className={taskLabel}>Finished on</span>
          <input type="date" value={completedOn} max={todayInDhaka()} onChange={(event) => setCompletedOn(event.target.value)} className={cn(taskField, 'h-11 sm:h-10')} />
          {errors.completedOn && <span role="alert" className="mt-1 block text-[11px] font-medium text-rose-600">{errors.completedOn}</span>}
        </label>
        <label className="block">
          <span className={taskLabel}>Expenses</span>
          <select value={expensesStatus} onChange={(event) => setExpensesStatus(event.target.value)} className={cn(taskField, 'h-11 sm:h-10')}>
            <option value="recorded">All recorded</option>
            <option value="pending_more">More to come</option>
          </select>
        </label>
      </div>
      <label className="block">
        <span className={taskLabel}>Still to do <span className="text-slate-400">(optional)</span></span>
        <textarea value={followUp} onChange={(event) => setFollowUp(event.target.value)} rows={2} className={cn(taskField, 'resize-none py-2.5 leading-5')} />
      </label>
      {failure && <p role="alert" className="text-xs font-medium text-rose-600">{failure}</p>}
      <div className="flex flex-wrap gap-2">
        <button type="submit" disabled={saving || checking || dirty} className={taskButton('primary')}>{saving ? 'Sending…' : checking ? 'Checking photos…' : 'Send for review'}</button>
        <button type="button" onClick={onCancel} className={taskButton('quiet')}>Cancel</button>
      </div>
    </form>
  )
}

/**
 * What can happen to the task next, as one row of buttons; the block, cancel and completion forms open in its place.
 * A blocked, cancelled or sent-back task shows why above the buttons. `children` adds more buttons (the manager's follow-ups).
 */
export function TaskWorkflow({ task, role, onSetStatus, onSubmitCompletion, children }) {
  const [panel, setPanel] = useState(null)
  const canCancel = can(role.id, 'tasks.cancel')
  // Only the assignee does the work. The manager reviews it, so approving and doing are never the same person.
  const canMove = can(role.id, 'tasks.progress') && isAssignedTo(task, role.user)
  const active = ['open', 'in_progress', 'blocked'].includes(task.status)
  const close = () => setPanel(null)

  // The panel closes only once the change has really been made. If it was refused or the server could not be reached, the page
  // has already said why, and the form stays open with what was typed (before, it closed at once and the text and photos were lost).
  const run = async (action) => {
    try {
      const worked = await action()
      if (worked === false) return false
      close()
      return true
    } catch (error) {
      window.alert(error instanceof Error ? error.message : 'That change was not allowed.')
      return false
    }
  }

  const note = task.status === 'blocked' ? ['Blocked', task.blockedReason]
    : task.status === 'cancelled' ? ['Cancelled', task.cancelReason]
      : task.status === 'in_progress' && task.lastReturn ? [`Sent back by ${firstName(task.lastReturn.by)}`, task.lastReturn.note]
        : null

  const buttons = [
    canMove && task.status === 'open' && <button key="start" type="button" onClick={() => run(() => onSetStatus('in_progress'))} className={taskButton('primary')}>Start work</button>,
    canMove && task.status === 'in_progress' && <button key="finish" type="button" onClick={() => setPanel('complete')} className={taskButton('primary')}>Mark as done</button>,
    canMove && task.status === 'in_progress' && <button key="block" type="button" onClick={() => setPanel('block')} className={taskButton('secondary')}>Report blocked</button>,
    canMove && task.status === 'blocked' && <button key="resume" type="button" onClick={() => run(() => onSetStatus('in_progress'))} className={taskButton('primary')}>Resume work</button>,
    canCancel && isTaskClosed(task) && <button key="reopen" type="button" onClick={() => run(() => onSetStatus('open'))} className={taskButton('secondary')}>Reopen task</button>,
  ].filter(Boolean)
  const cancellable = canCancel && active
  const hasButtons = buttons.length > 0 || Children.toArray(children).length > 0 || cancellable

  if (!note && !hasButtons) return null

  return (
    <section aria-label="Actions" className="mt-5 space-y-3">
      {note && (
        <p className={cn('rounded-lg px-3 py-2.5 text-xs leading-5', task.status === 'cancelled' ? 'bg-slate-50 text-slate-700' : 'bg-amber-50 text-amber-900')}>
          <strong className="font-semibold">{note[0]}:</strong> {note[1]}
        </p>
      )}
      {!panel && hasButtons && (
        <div className="flex flex-wrap items-center gap-2">
          {buttons}
          {children}
          {cancellable && <button type="button" onClick={() => setPanel('cancel')} className={taskButton('danger', 'sm:ml-auto')}>Cancel task</button>}
        </div>
      )}
      {panel === 'block' && <ReasonForm confirmLabel="Mark blocked" onCancel={close} onConfirm={(reason) => run(() => onSetStatus('blocked', reason))} />}
      {panel === 'cancel' && <ReasonForm confirmLabel="Cancel task" backLabel="Keep task" danger onCancel={close} onConfirm={(reason) => run(() => onSetStatus('cancelled', reason))} />}
      {panel === 'complete' && <CompletionForm onCancel={close} onSubmit={(submission) => run(() => onSubmitCompletion(submission))} />}
    </section>
  )
}
