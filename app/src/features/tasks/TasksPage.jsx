import { Plus, X } from 'lucide-react'
import { useMemo, useState } from 'react'
import { useSearchParams } from 'react-router-dom'
import { ExpenseFormModal } from '@/features/budget/ExpenseFormModal'
import { NextMeeting } from '@/features/tasks/components/NextMeeting'
import { TaskDetailDrawer } from '@/features/tasks/components/TaskDetailDrawer'
import { TaskFormModal } from '@/features/tasks/components/TaskFormModal'
import { TaskList } from '@/features/tasks/components/TaskList'
import { Toast } from '@/shared/components/Toast'
import { capsule, capsuleRow } from '@/shared/components/capsule'
import { isTaskClosed } from '@/domain/status'
import { useApp } from '@/store/useApp'
import { useNotice } from '@/shared/hooks/useNotice'
import { cn } from '@/shared/utils/cn'
import { describeEmailResult, describeTaskFollowUp } from '@/features/notifications/communications'
import { formatBdt } from '@/shared/utils/currency'
import { assignableMembers, beforeReportFor, createActivity, formatTaskDate, isTaskOverdue, orderTasks } from '@/domain/tasks'

const isActive = (task) => ['open', 'in_progress', 'blocked'].includes(task.status)
const isAwaiting = (task) => task.status === 'awaiting_verification'

// The filters at the top, in the order the work needs each person. The manager signs work off; the coordinator does it.
const TABS = {
  manager: [
    { id: 'review', label: 'To approve', match: isAwaiting, empty: 'Nothing to approve right now.' },
    { id: 'active', label: 'Active', match: isActive, empty: 'No open tasks.' },
    { id: 'overdue', label: 'Overdue', match: isTaskOverdue, empty: 'Nothing is overdue.' },
    { id: 'done', label: 'Done', match: isTaskClosed, empty: 'No finished tasks yet.' },
  ],
  coordinator: [
    { id: 'todo', label: 'To do', match: isActive, empty: 'Nothing to do right now.' },
    { id: 'submitted', label: 'Submitted', match: isAwaiting, empty: 'Nothing waiting for review.' },
    { id: 'done', label: 'Done', match: isTaskClosed, empty: 'No finished tasks yet.' },
  ],
}

export function TasksPage() {
  const {
    role, can, scope, sites, tasks, expenses, teamMembers, notificationLogs, createTask, updateTaskPlan, addTaskComment,
    setTaskStatus, submitCompletion, reviewCompletion, addExpense, reviewExpense,
    emailTaskReminder, addTaskBudget,
  } = useApp()
  const [searchParams, setSearchParams] = useSearchParams()
  const [notice, showNotice, noticeTone] = useNotice(3500)
  const [expenseFormOpen, setExpenseFormOpen] = useState(false)
  const [search, setSearch] = useState('')
  // A lake's page links here with ?site= to show only that lake's tasks; it shows as a chip that clears the filter.
  const [siteId, setSiteId] = useState(() => (!searchParams.get('new') && searchParams.get('site')) || null)
  const canCreate = can('tasks.create')
  const selectedTaskId = searchParams.get('task')
  const createOpen = canCreate && searchParams.get('new') === 'task'
  const initialSiteId = searchParams.get('site')
  const sourceReport = scope.communityReports.find((item) => item.id === searchParams.get('report') && item.status === 'verified') ?? null

  // A coordinator's scope already contains only their own tasks; the manager sees them all.
  const roleTasks = scope.tasks
  const tabs = TABS[role.id] ?? TABS.manager
  const selectedTask = roleTasks.find((task) => task.id === selectedTaskId) ?? null
  // Open on the tab of a task opened by link; otherwise on the first tab with something in it (the tabs are in order of need).
  const [tabId, setTabId] = useState(() => {
    const startTasks = siteId ? roleTasks.filter((task) => task.siteId === siteId) : roleTasks
    return (tabs.find((tab) => selectedTask && tab.match(selectedTask)) ?? tabs.find((tab) => startTasks.some(tab.match)) ?? tabs.find((tab) => tab.match({ status: 'open' }))).id
  })
  const tab = tabs.find((item) => item.id === tabId) ?? tabs[0]
  const site = scope.sites.find((item) => item.id === siteId) ?? null

  const searched = useMemo(() => {
    const term = search.trim().toLowerCase()
    return roleTasks.filter((task) => (!site || task.siteId === site.id) && (!term || `${task.id} ${task.title} ${task.site} ${task.assignee}`.toLowerCase().includes(term)))
  }, [roleTasks, search, site])
  const counts = Object.fromEntries(tabs.map((item) => [item.id, searched.filter(item.match).length]))
  const shown = useMemo(() => orderTasks(searched.filter(tab.match)), [searched, tab])

  const selectedLogs = useMemo(
    () => selectedTask ? notificationLogs.filter((log) => log.taskId === selectedTask.id) : [],
    [notificationLogs, selectedTask],
  )
  const assignees = useMemo(() => assignableMembers(teamMembers), [teamMembers])
  const isManager = role.id !== 'coordinator'

  function openTask(taskId) {
    setSearchParams({ task: taskId })
  }

  function closePanel() {
    setSearchParams({}, { replace: true })
  }

  function openTaskForm() {
    setSearchParams({ new: 'task' })
  }

  async function handleCreate(task) {
    const highestId = tasks.reduce((highest, item) => Math.max(highest, Number(item.id.replace('TL-', '')) || 0), 100)
    try {
      // With the server the id comes back from it; the number made here is only used by the local demo.
      const { id, followUp } = await createTask({
        ...task,
        id: `TL-${highestId + 1}`,
        due: formatTaskDate(task.dueDate),
        status: 'open',
        assignedBy: role.user.name,
        createdAt: new Date().toISOString(),
        comments: [],
        activityHistory: [createActivity(task.reportId ? `Task created from verified report ${task.reportId}` : 'Task created', role.user.name)],
      })
      setSearchParams({ task: id }, { replace: true })
      // A new task is active work: show the list it is in.
      setTabId(tabs.find((item) => item.match({ status: 'open' }))?.id ?? tabId)
      showNotice(`${id} created and added to the TerraLink schedule.`)
      followUp.then((logs) => showNotice(describeTaskFollowUp(id, logs)))
    } catch (error) {
      showNotice(error instanceof Error ? error.message : 'The task could not be created.', 'error')
    }
  }

  function handleUpdate(changes) {
    const memberChanged = changes.assignee !== selectedTask.assignee
    const action = memberChanged ? `Task reassigned to ${changes.assignee}` : 'Task plan updated'
    return guarded(() => updateTaskPlan(selectedTask.id, { ...changes, due: formatTaskDate(changes.dueDate) }, createActivity(action, role.user.name)), `${selectedTask.id} updated.`)()
  }

  /**
   * Runs a change that may be refused (by a local rule, or by the server) and says so in the notice instead of throwing.
   * Resolves true when it worked and false when it did not, so a form can stay open with what the person typed.
   */
  function guarded(action, success) {
    return async (...args) => {
      try {
        await action(...args)
        if (success) showNotice(success)
        return true
      } catch (error) {
        showNotice(error instanceof Error ? error.message : 'That change was not allowed.', 'error')
        return false
      }
    }
  }

  async function handleExpense(expense) {
    const highestId = expenses.reduce((highest, item) => Math.max(highest, Number(item.id.replace('EXP-', '')) || 0), 0)
    const id = `EXP-${String(highestId + 1).padStart(3, '0')}`
    const entry = await addExpense({ ...expense, id, createdBy: role.user.name, createdAt: new Date().toISOString() }, createActivity(expense.topUp ? `${formatBdt(expense.amount)} expense recorded with a request for ${formatBdt(expense.topUp.amount)} extra budget` : `${formatBdt(expense.amount)} expense recorded`, role.user.name))
    setExpenseFormOpen(false)
    showNotice(entry.approvalStatus === 'approved'
      ? `${entry.id} recorded${entry.autoApproved ? ' within the budget and accepted' : ' and approved'}.`
      : `${entry.id} sent for approval with a request for ${formatBdt(entry.topUp?.amount)} of extra budget.`)
  }

  function handleComment(text) {
    const now = new Date()
    const displayDate = new Intl.DateTimeFormat('en-GB', { day: '2-digit', month: 'short', year: 'numeric' }).format(now)
    return guarded(() => addTaskComment(
      selectedTask.id,
      { id: `comment-${Date.now()}`, author: role.user.name, text, time: displayDate },
      createActivity('Inspection note added', role.user.name),
    ), 'Inspection note added.')()
  }

  return (
    <div className="animate-fade-in space-y-5 pb-8">
      {!isManager && <NextMeeting meetings={scope.meetings} />}

      <div className="flex flex-wrap items-center gap-2">
        <div role="group" aria-label="Show tasks" className={cn(capsuleRow, 'gap-1')}>
          {tabs.map(({ id, label }) => (
            <button key={id} type="button" aria-pressed={tab.id === id} onClick={() => setTabId(id)} className={capsule(tab.id === id, 'sm')}>
              {label}<span className={cn('tabular-nums', tab.id === id ? 'text-slate-500' : 'text-slate-400')}>{counts[id]}</span>
            </button>
          ))}
        </div>
        {site && (
          <button type="button" onClick={() => setSiteId(null)} aria-label={`Show tasks at every lake, not only ${site.name}`} className={capsule(true, 'sm')}>
            {site.name}<X size={13} className="text-slate-500" />
          </button>
        )}
        <div className="flex w-full items-center gap-2 sm:ml-auto sm:w-auto">
          <input type="search" value={search} onChange={(event) => setSearch(event.target.value)} placeholder="Search tasks" aria-label="Search tasks" className="h-9 min-w-0 flex-1 rounded-lg border border-slate-200 bg-white px-3 text-xs text-slate-700 outline-none placeholder:text-slate-400 focus:border-brand-400 sm:w-56 sm:flex-none" />
          {canCreate && <button type="button" onClick={openTaskForm} className="inline-flex h-9 shrink-0 items-center gap-1.5 rounded-lg bg-brand-700 px-3.5 text-xs font-semibold text-white transition-colors hover:bg-brand-800"><Plus size={15} />New task</button>}
        </div>
      </div>

      <section aria-label={tab.label} className="overflow-hidden rounded-xl border border-slate-200 bg-white shadow-card">
        {shown.length ? (
          <TaskList tasks={shown} selectedId={selectedTask?.id} showPerson={isManager} showStage={tab.id !== 'review' && tab.id !== 'submitted'} onOpen={openTask} />
        ) : search.trim() ? (
          <p className="px-5 py-12 text-center text-xs text-slate-500">No tasks match. <button type="button" onClick={() => setSearch('')} className="font-semibold text-slate-700 hover:text-slate-900">Clear search</button></p>
        ) : (
          <p className="px-5 py-12 text-center text-xs text-slate-500">{tab.empty}</p>
        )}
      </section>

      <TaskFormModal key={searchParams.toString()} open={createOpen} sites={sites} members={assignees} initialSiteId={initialSiteId} initialAssignee={searchParams.get('assignee')} report={sourceReport} onClose={closePanel} onCreate={handleCreate} />
      {selectedTask && (
        <TaskDetailDrawer
          key={selectedTask.id}
          task={selectedTask}
          report={beforeReportFor(selectedTask, scope.evidenceReports)}
          site={sites.find((item) => item.id === selectedTask.siteId)}
          expenses={scope.expenses}
          role={role}
          members={assignees}
          logs={selectedLogs}
          onClose={closePanel}
          onUpdate={handleUpdate}
          onAddComment={handleComment}
          onSetStatus={guarded((status, reason) => setTaskStatus(selectedTask.id, status, reason), 'Task updated.')}
          onSubmitCompletion={guarded((submission) => submitCompletion(selectedTask.id, submission), 'Completion evidence submitted. The project manager can now review it.')}
          onReviewCompletion={guarded((review) => reviewCompletion(selectedTask.id, review), 'Review recorded.')}
          onAddExpense={() => setExpenseFormOpen(true)}
          onReviewExpense={guarded((expenseId, decision, note) => reviewExpense(expenseId, decision, note))}
          onAddBudget={guarded((amount, reason) => addTaskBudget(selectedTask.id, amount, reason), `${selectedTask.id}'s budget was raised.`)}
          onEmailReminder={() => emailTaskReminder(selectedTask).then((log) => showNotice(describeEmailResult([log], 'reminder'))).catch((error) => showNotice(error.message, 'error'))}
        />
      )}
      {selectedTask && <ExpenseFormModal key={`expense-${selectedTask.id}`} open={expenseFormOpen} lockTask tasks={[selectedTask]} initialTaskId={selectedTask.id} onClose={() => setExpenseFormOpen(false)} onCreate={handleExpense} />}
      <Toast message={notice} tone={noticeTone} />
    </div>
  )
}
