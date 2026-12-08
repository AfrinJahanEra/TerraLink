import { isTaskClosed, TASK_STATUS } from '../../constants/status'
import { taskBudget } from '../../utils/budget'
import { cn } from '../../utils/cn'
import { formatBdt } from '../../utils/currency'
import { formatTaskDate, isTaskOverdue, relativeDue } from '../../utils/tasks'

const firstName = (name) => name?.split(' ')[0] ?? 'someone'
const onDay = (iso) => (iso ? `, ${formatTaskDate(iso.slice(0, 10))}` : '')

/** One short line that says why the task is where it is, when that is worth saying. */
function context(task) {
  if (task.status === 'blocked' && task.blockedReason) return task.blockedReason
  if (task.status === 'in_progress' && task.lastReturn) return `Sent back: ${task.lastReturn.note}`
  const latest = task.submissions?.at(-1)
  if (task.status === 'awaiting_verification' && latest) return `Submitted by ${firstName(latest.submittedBy)}${onDay(latest.submittedAt)}`
  if (task.status === 'completed' && task.resolution) return `Signed off by ${firstName(task.resolution.by)}${onDay(task.resolution.at)}`
  return null
}

function TaskRow({ task, active, showPerson, showStage, onOpen }) {
  const overdue = isTaskOverdue(task)
  const due = isTaskClosed(task) ? task.due : relativeDue(task)
  const urgent = task.priority === 'High' || task.priority === 'Urgent'
  // Open and completed are the plain cases; only the in-between stages are named.
  const stage = showStage && !['open', 'completed'].includes(task.status) ? TASK_STATUS[task.status].label : null
  const why = context(task)
  const dueClass = overdue ? 'font-medium text-rose-600' : 'text-slate-500'

  return (
    <li>
      <button
        type="button"
        onClick={() => onOpen(task.id)}
        aria-current={active ? 'true' : undefined}
        className={cn(
          'grid w-full gap-y-1 px-5 py-3.5 text-left transition-colors hover:bg-slate-50 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-inset focus-visible:ring-brand-400 lg:items-center lg:gap-x-6',
          showPerson ? 'lg:grid-cols-[minmax(0,1fr)_9rem_8.5rem_6rem]' : 'lg:grid-cols-[minmax(0,1fr)_8.5rem_6rem]',
          active && 'bg-slate-50 shadow-[inset_3px_0_0_var(--color-brand-700)]',
        )}
      >
        <span className="min-w-0">
          <span className="block text-[13px] font-semibold leading-5 text-slate-900">{task.title}</span>
          <span className="mt-0.5 flex flex-wrap items-center gap-x-1.5 text-xs text-slate-500">
            <span className="tabular-nums">{task.id}</span>
            <span aria-hidden="true">·</span>
            <span>{task.site}</span>
            {stage && <><span aria-hidden="true">·</span><span className={task.status === 'blocked' ? 'font-medium text-amber-700' : 'text-slate-700'}>{stage}</span></>}
            {urgent && !isTaskClosed(task) && <><span aria-hidden="true">·</span><span className="font-medium text-slate-700">{task.priority} priority</span></>}
          </span>
          {why && <span className="mt-1 block truncate text-xs text-slate-500">{why}</span>}
        </span>

        {showPerson && <span className="hidden truncate text-xs text-slate-600 lg:block">{task.assignee}</span>}
        <span className={cn('hidden text-xs tabular-nums lg:block', dueClass)}>{due}</span>
        <span className="hidden text-right text-xs font-medium tabular-nums text-slate-700 lg:block">{formatBdt(taskBudget(task))}</span>

        {/* Phones: the three right-hand columns become one line. */}
        <span className="flex flex-wrap items-center gap-x-1.5 text-xs text-slate-500 lg:hidden">
          {showPerson && <><span>{task.assignee}</span><span aria-hidden="true">·</span></>}
          <span className={cn('tabular-nums', dueClass)}>{due}</span>
          <span aria-hidden="true">·</span>
          <span className="tabular-nums">{formatBdt(taskBudget(task))}</span>
        </span>
      </button>
    </li>
  )
}

/** Tasks one per row: what it is and where, then who, when and how much. The open task is marked. */
export function TaskList({ tasks, selectedId, showPerson, showStage, onOpen }) {
  return (
    <ul className="divide-y divide-slate-100">
      {tasks.map((task) => (
        <TaskRow key={task.id} task={task} active={task.id === selectedId} showPerson={showPerson} showStage={showStage} onOpen={onOpen} />
      ))}
    </ul>
  )
}
