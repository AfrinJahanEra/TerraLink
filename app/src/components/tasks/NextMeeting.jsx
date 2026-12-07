import { CalendarDays } from 'lucide-react'
import { useMemo } from 'react'
import { buildScheduleItems, formatDateLabel, todayKey } from '../../utils/schedule'

const GOOGLE_CALENDAR = 'https://calendar.google.com/calendar/r'

/** The next scheduled meeting or field visit, in one line. It opens the Meet call or the calendar event. */
export function NextMeeting({ meetings, className = '' }) {
  const { next, more } = useMemo(() => {
    const today = todayKey()
    const upcoming = buildScheduleItems({ meetings: meetings.filter((meeting) => meeting.status === 'scheduled') }).filter((item) => item.date >= today)
    return { next: upcoming[0], more: upcoming.length - 1 }
  }, [meetings])

  return (
    <p className={`flex min-w-0 items-center gap-2 text-xs text-slate-500 ${className}`}>
      <CalendarDays size={14} className="shrink-0 text-slate-400" />
      {next ? (
        <>
          <span className="shrink-0">Next:</span>
          <a href={next.record.meetUrl || next.record.calendarUrl || GOOGLE_CALENDAR} target="_blank" rel="noreferrer" className="min-w-0 truncate font-semibold text-slate-800 hover:underline">
            {formatDateLabel(next.date)}, {next.record.startTime} · {next.title}
          </a>
          {more > 0 && <a href={GOOGLE_CALENDAR} target="_blank" rel="noreferrer" className="shrink-0 font-medium hover:text-slate-800">+{more} more</a>}
        </>
      ) : <span>No meetings coming up</span>}
    </p>
  )
}
