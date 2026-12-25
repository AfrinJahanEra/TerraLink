import { Plus, Video } from 'lucide-react'
import { useMemo, useState } from 'react'
import { CrewCard, StaffRow } from '@/features/team/components/MemberViews'
import { MemberModal } from '@/features/team/components/MemberModal'
import { MeetingsList } from '@/features/meetings/components/MeetingsList'
import { Toast } from '@/shared/components/Toast'
import { isTaskClosed } from '@/domain/status'
import { useApp } from '@/store/useApp'
import { useMeeting } from '@/features/meetings/useMeeting'
import { useNotice } from '@/shared/hooks/useNotice'
import { isFieldCoordinator, orderTasks } from '@/domain/tasks'

const count = (value) => <span className="ml-1.5 font-normal tabular-nums text-slate-400">{value}</span>
const heading = 'text-sm font-semibold text-slate-900'

/**
 * The field team, each person's workload against their limit with their open tasks, then everyone else.
 * Meeting creates a Google Meet with whichever team members are picked.
 */
export function TeamPage() {
  const { can, scope, tasks, teamMembers, changeMeeting, cancelMeeting, addTeamMember, updateTeamMember, createAccount, changeAccount, setAccountPassword, resendInvite } = useApp()
  const { openMeeting, canMeet } = useMeeting()
  const [editingMember, setEditingMember] = useState(null)
  const [modalOpen, setModalOpen] = useState(false)
  const [modalVersion, setModalVersion] = useState(0)
  const [notice, showNotice, noticeTone] = useNotice(2600)
  const canManage = can('team.manage')
  const canAdd = can('accounts.manage') // only the admin adds and invites people
  // Only the admin (and only with the server) can give someone a sign-in; the dialogs grow those controls for them.
  const managers = teamMembers.filter((member) => member.appRole === 'manager' && !member.deactivated)
  const accounts = can('accounts.manage') && createAccount ? { create: createAccount, change: changeAccount, setPassword: setAccountPassword, resendInvite, managers } : null

  const openTasks = useMemo(() => {
    const byPerson = new Map()
    for (const task of orderTasks(tasks.filter((item) => !isTaskClosed(item)))) byPerson.set(task.assigneeId || task.assignee, [...(byPerson.get(task.assigneeId || task.assignee) ?? []), task])
    return byPerson
  }, [tasks])

  const active = teamMembers.filter((member) => !member.deactivated)
  const crew = active.filter(isFieldCoordinator)
  const staff = active.filter((member) => !isFieldCoordinator(member))
  const former = teamMembers.filter((member) => member.deactivated)
  // The dialog follows the person as the admin changes their access, so it always shows the current state.
  const editing = editingMember ? teamMembers.find((member) => member.id === editingMember.id) ?? editingMember : null

  function openForm(member = null) {
    setEditingMember(member)
    setModalVersion((value) => value + 1)
    setModalOpen(true)
  }

  async function saveMember(changes) {
    const duplicate = teamMembers.some((member) => (
      member.id !== editingMember?.id
      && (member.email.toLowerCase() === changes.email.toLowerCase() || member.name.toLowerCase() === changes.name.toLowerCase())
    ))
    if (duplicate) {
      showNotice('A team member with this name or email already exists.', 'error')
      return
    }
    try {
      if (editingMember) {
        await updateTeamMember(editingMember.id, changes)
        showNotice(`${changes.name} updated.`)
      } else {
        await addTeamMember({ ...changes, id: `member-${Date.now()}` })
        showNotice(`${changes.name} added.`)
      }
      setModalOpen(false)
    } catch (error) {
      showNotice(error instanceof Error ? error.message : 'The team record could not be saved.', 'error')
    }
  }

  return (
    <div className="animate-fade-in space-y-8 pb-8">
      <section aria-label="Field team">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <h2 className={heading}>Field team{count(crew.length)}</h2>
          <div className="flex items-center gap-2">
            {canMeet && <button type="button" onClick={() => openMeeting({ title: 'Team meeting' })} className="inline-flex h-9 shrink-0 items-center gap-1.5 rounded-lg border border-slate-200 bg-white px-3.5 text-xs font-semibold text-slate-700 transition-colors hover:bg-slate-50"><Video size={15} className="text-slate-500" />Meeting</button>}
            {canAdd && <button type="button" onClick={() => openForm()} className="inline-flex h-9 shrink-0 items-center gap-1.5 rounded-lg bg-brand-700 px-3.5 text-xs font-semibold text-white transition-colors hover:bg-brand-800"><Plus size={15} />Add member</button>}
          </div>
        </div>
        {crew.length ? (
          <div className="mt-3 grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
            {crew.map((member) => <CrewCard key={member.id} member={member} tasks={openTasks.get(member.id) ?? openTasks.get(member.name) ?? []} canEdit={canManage} canAssign={can('tasks.create')} onEdit={openForm} />)}
          </div>
        ) : <p className="mt-3 rounded-xl border border-dashed border-slate-300 px-5 py-10 text-center text-xs text-slate-500">No field coordinators yet.</p>}
      </section>

      {staff.length > 0 && (
        <section aria-label="Office">
          <h2 className={heading}>Office{count(staff.length)}</h2>
          <ul className="mt-3 divide-y divide-slate-100 overflow-hidden rounded-xl border border-slate-200 bg-white shadow-card">
            {staff.map((member) => <StaffRow key={member.id} member={member} canEdit={canManage} onEdit={openForm} />)}
          </ul>
        </section>
      )}

      {former.length > 0 && (
        <section aria-label="Deactivated">
          <h2 className={heading}>Deactivated{count(former.length)}</h2>
          <ul className="mt-3 divide-y divide-slate-100 overflow-hidden rounded-xl border border-slate-200 bg-white shadow-card">
            {former.map((member) => <StaffRow key={member.id} member={member} canEdit={canManage} onEdit={openForm} />)}
          </ul>
        </section>
      )}

      {can('schedule.manage') && (
        <MeetingsList
          meetings={scope.meetings ?? []}
          canManage
          onChange={async (meetingId, changes) => {
            try {
              await changeMeeting(meetingId, changes)
              showNotice('Meeting changed. Everyone invited was emailed. If it is also in Google Calendar, change that entry there too.')
            } catch (error) {
              showNotice(error instanceof Error ? error.message : 'The meeting could not be changed.', 'error')
              return false
            }
          }}
          onCancel={async (meetingId, reason) => {
            try {
              const { googleRemoved } = (await cancelMeeting(meetingId, reason)) ?? {}
              showNotice(googleRemoved === false ? 'Meeting cancelled and everyone was emailed. Remove it from Google Calendar yourself: this browser is not signed in to Google.' : 'Meeting cancelled. Everyone invited was told.')
            } catch (error) {
              showNotice(error instanceof Error ? error.message : 'The meeting could not be cancelled.', 'error')
              return false
            }
          }}
        />
      )}

      <MemberModal key={`${editingMember?.id ?? 'new'}-${modalVersion}`} open={modalOpen} member={editing} onClose={() => setModalOpen(false)} onSave={saveMember} accounts={accounts} onAccountDone={(message) => { showNotice(message); if (!editingMember) setModalOpen(false) }} />
      <Toast message={notice} tone={noticeTone} />
    </div>
  )
}
