import { GitPullRequest } from 'lucide-react'
import { useState } from 'react'
import { changelogByDay, savedChangelog, whenText } from './docsModel'

const AREA_STYLE = {
  App: 'bg-sky-50 text-sky-800 ring-sky-200',
  Server: 'bg-violet-50 text-violet-800 ring-violet-200',
  Models: 'bg-amber-50 text-amber-800 ring-amber-200',
  Docs: 'bg-slate-50 text-slate-700 ring-slate-200',
  CI: 'bg-slate-50 text-slate-700 ring-slate-200',
}
const FIRST = 4

const dayText = (iso) => new Intl.DateTimeFormat('en-GB', { day: 'numeric', month: 'short', year: 'numeric', timeZone: 'UTC' }).format(new Date(`${iso}T00:00:00Z`))

/**
 * A ```changelog block: every pull request merged into main, newest first, a day at a time, each with the parts of the
 * repository it changed and a link to it on GitHub. Read from the history saved by app/scripts/docs-data.mjs.
 */
export function Changelog() {
  const { entries, savedAt } = savedChangelog()
  const days = changelogByDay(entries)
  const [all, setAll] = useState(false)
  if (!days.length) return <p className="text-sm italic text-slate-500">No merged pull requests were saved with this copy of the page.</p>
  const shown = all ? days : days.slice(0, FIRST)
  return (
    <div className="space-y-4">
      <p className="text-xs font-medium text-slate-500">{entries.length} pull requests, read from the repository&rsquo;s history {whenText(savedAt)}.</p>
      <ol className="relative space-y-6 border-l border-slate-200 pl-6">
        {shown.map((day) => (
          <li key={day.date} className="relative print:break-inside-avoid">
            <span aria-hidden="true" className="absolute -left-[29px] top-1 size-2.5 rounded-full bg-brand-600 ring-4 ring-white" />
            <p className="text-xs font-semibold uppercase tracking-wider text-slate-500"><time dateTime={day.date}>{dayText(day.date)}</time></p>
            <ul className="mt-2 space-y-2">
              {day.entries.map((entry) => (
                <li key={entry.number} className="rounded-lg border border-slate-200 bg-white px-3.5 py-2.5">
                  <div className="flex flex-wrap items-start justify-between gap-x-3 gap-y-1">
                    <a href={entry.url} target="_blank" rel="noopener noreferrer" className="min-w-0 text-sm font-semibold leading-5 text-slate-900 hover:text-brand-800">{entry.title}</a>
                    <a href={entry.url} target="_blank" rel="noopener noreferrer" className="inline-flex shrink-0 items-center gap-1 text-xs font-semibold tabular-nums text-brand-700 hover:text-brand-900"><GitPullRequest size={13} aria-hidden="true" />#{entry.number}</a>
                  </div>
                  {(entry.areas.length > 0 || entry.files) && (
                    <p className="mt-1.5 flex flex-wrap items-center gap-1.5 text-[11px]">
                      {entry.areas.map((area) => <span key={area} className={`rounded-full px-2 py-px font-semibold ring-1 ring-inset ${AREA_STYLE[area] ?? AREA_STYLE.Docs}`}>{area}</span>)}
                      {entry.files > 0 && <span className="text-slate-400">{entry.files} {entry.files === 1 ? 'file' : 'files'}</span>}
                    </p>
                  )}
                </li>
              ))}
            </ul>
          </li>
        ))}
      </ol>
      {days.length > FIRST && (
        <button type="button" onClick={() => setAll((value) => !value)} className="text-sm font-semibold text-brand-700 hover:text-brand-900 print:hidden">
          {all ? 'Show the latest only' : `Show all ${entries.length} pull requests`}
        </button>
      )}
    </div>
  )
}
