import { useCallback, useMemo, useState } from 'react'
import { MeetingContext } from './meetingContext'
import { useApp } from '@/store/useApp'
import { MeetingModal } from '@/features/meetings/components/MeetingModal'

/** Lets any page open the Google Meet dialog with `openMeeting(prefill)`; the dialog itself is rendered once, here. */
export function MeetingProvider({ children }) {
  const { role, can, sites, teamMembers, scheduleMeeting } = useApp()
  const [request, setRequest] = useState(null)
  const canMeet = can('schedule.manage')

  const openMeeting = useCallback((prefill = {}) => setRequest({ ...prefill, key: Date.now() }), [])
  const value = useMemo(() => ({ openMeeting, canMeet }), [openMeeting, canMeet])
  const site = request?.site ?? sites.find((item) => item.id === (request?.task?.siteId ?? request?.siteId))

  return (
    <MeetingContext.Provider value={value}>
      {children}
      {request && canMeet && (
        <MeetingModal
          key={request.key}
          request={{ ...request, site }}
          // The organiser is always in the meeting, so only the others are offered.
          members={teamMembers.filter((member) => member.name !== role?.user.name)}
          onClose={() => setRequest(null)}
          onCreate={(form) => scheduleMeeting({ ...form, task: request.task ?? null, siteId: site?.id ?? '' })}
        />
      )}
    </MeetingContext.Provider>
  )
}
