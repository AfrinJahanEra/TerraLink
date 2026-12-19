import { Briefcase, ChevronRight, ChevronsUpDown, GraduationCap, Mail, RefreshCw, Search } from 'lucide-react'
import { useState } from 'react'
import { cn } from '@/shared/utils/cn'
import { SLOW_MS, STAT_LABELS, endpointList, featureStatus, featureSummary, initialsOf, photoUrl, statusSummary, whenText } from './docsModel'
import { EndpointDetail } from './EndpointDetail'
import { STATE_STYLE } from './statusStyle'
import { useServiceStatus } from './useServiceStatus'


function Unavailable({ what, one = false }) {
  return (
    <p className="text-sm italic text-slate-500">
      {what} {one ? 'comes' : 'come'} from the running TerraLink server. This copy of the page has no server to ask, so it is not shown here.
    </p>
  )
}

/** Where a block's facts came from: the running server, or (with no server) the demo workspace and the saved snapshot. */
function Source({ live, what }) {
  if (!live?.saved_at) return <p className="text-xs font-medium text-slate-500">{what === 'stats' ? 'Live from the database' : 'Read from the running server'}</p>
  const text = what === 'stats'
    ? 'Counted from the demo workspace in your browser: the sample records plus anything you add.'
    : `Saved from the code on ${whenText(live.saved_at)}. On a TerraLink server this is read live.`
  return <p className="text-xs font-medium text-slate-500">{text}</p>
}

/** Counts read from the database when the page opened (or, with no server, from the demo workspace). Only counts with a name. */
function Stats({ live }) {
  const entries = Object.entries(live?.stats ?? {}).filter(([key]) => STAT_LABELS[key])
  if (!entries.length) return <Unavailable what="The live numbers" />
  return (
    <div className="space-y-2">
      <Source live={live} what="stats" />
      <dl className="grid grid-cols-2 gap-x-10 gap-y-5 sm:grid-cols-3 lg:grid-cols-5">
        {entries.map(([key, count]) => (
          <div key={key} className="flex flex-col-reverse justify-end print:break-inside-avoid">
            <dt className="mt-1 flex items-center gap-1.5 text-[13px] font-medium leading-4 text-slate-600">{STAT_LABELS[key]}</dt>
            <dd className="text-[28px] font-bold leading-9 tracking-tight tabular-nums text-slate-900">{Number(count).toLocaleString('en')}</dd>
          </div>
        ))}
      </dl>
    </div>
  )
}

const shortDate = (iso) => new Intl.DateTimeFormat('en-GB', { day: 'numeric', month: 'short', timeZone: 'UTC' }).format(new Date(iso))

/** One series as columns, one a week. Each column says its week and count when pointed at or read by a screen reader. */
function WeekColumns({ series, weeks }) {
  const max = Math.max(1, ...series.counts)
  return (
    <figure className="rounded-xl border border-slate-200 p-4 print:break-inside-avoid">
      <figcaption className="flex items-baseline justify-between gap-2">
        <span className="text-[13px] font-semibold text-slate-700">{series.label}</span>
        <span className="text-2xl font-bold tabular-nums tracking-tight text-slate-900">{series.total}</span>
      </figcaption>
      <ol className="mt-3 flex h-20 items-end gap-[3px]" aria-label={`${series.label}, a week at a time`}>
        {series.counts.map((count, index) => (
          <li key={weeks[index]} className="flex h-full flex-1 items-end" title={`Week of ${shortDate(weeks[index])}: ${count}`}>
            <span className="sr-only">Week of {shortDate(weeks[index])}: {count}</span>
            <span aria-hidden="true" className={cn('block w-full rounded-t-[3px]', count ? 'bg-brand-600' : 'bg-slate-100')} style={{ height: count ? `${Math.max(8, (count / max) * 100)}%` : '4px' }} />
          </li>
        ))}
      </ol>
      <p aria-hidden="true" className="mt-1.5 flex justify-between text-[10px] tabular-nums text-slate-400"><span>{shortDate(weeks[0])}</span><span>{shortDate(weeks.at(-1))}</span></p>
    </figure>
  )
}

/** Weekly activity: from the server's database when there is one, otherwise from the demo workspace in this browser. */
function Activity({ live }) {
  const activity = live?.activity
  if (!activity?.series?.length) {
    return <p className="text-sm italic text-slate-500">{live?.saved_at ? 'There are no dated records in your browser to count yet.' : 'This TerraLink server does not send the weekly activity. Update it to see the charts.'}</p>
  }
  return (
    <div className="space-y-3">
      <p className="text-xs font-medium text-slate-500">
        {live.saved_at
          ? `A week at a time, the ${activity.weeks.length} weeks up to ${shortDate(activity.end)}, the latest record in the demo workspace in your browser. Add a report in the demo and it shows here.`
          : `A week at a time, the ${activity.weeks.length} weeks up to ${shortDate(activity.end)}, from the database.`}
      </p>
      <div className="grid gap-3 sm:grid-cols-2 xl:grid-cols-4">
        {activity.series.map((series) => <WeekColumns key={series.key} series={series} weeks={activity.weeks} />)}
      </div>
    </div>
  )
}

function Features({ live }) {
  const summary = featureSummary(live)
  if (!summary) return <Unavailable what="The feature status" one />
  return (
    <div className="space-y-2">
      <Source live={live} what="features" />
      <p className="border-b border-slate-300 pb-2 text-xs font-semibold text-slate-500">{summary.text}{live.saved_at ? '' : ' on this server right now'}</p>
      <ul className="divide-y divide-slate-100">
        {live.features.map((feature) => {
          const status = featureStatus(feature.status)
          return (
            <li key={feature.name} className="flex flex-wrap items-center justify-between gap-x-4 gap-y-1 py-3">
              <span className="min-w-0">
                <span className="block text-sm font-semibold text-slate-900">{feature.name}</span>
                <span className="block text-xs text-slate-500">{feature.detail}</span>
              </span>
              <span className={cn('inline-flex shrink-0 items-center gap-1.5 rounded-full px-2.5 py-1 text-xs font-semibold ring-1 ring-inset', status.on ? 'bg-brand-50 text-brand-800 ring-brand-200' : 'bg-slate-50 text-slate-500 ring-slate-200')}>
                <span aria-hidden="true" className={cn('size-1.5 rounded-full', status.on ? 'bg-brand-600' : 'bg-slate-400')} />
                {status.label}
              </span>
            </li>
          )
        })}
      </ul>
    </div>
  )
}

function Models({ live }) {
  if (!live?.models) return <Unavailable what="The installed model files" />
  if (!live.models.length) return <p className="text-sm italic text-slate-500">No ONNX model files are installed on this server, so the AI checks are off here.</p>
  // From the server: files found on disk, with sizes. From the snapshot: what each model is for, as the manifest says.
  const saved = live.models.some((model) => model.size_mb == null)
  const head = 'border border-slate-300 px-3 py-2'
  const cell = 'border border-slate-300 px-3 py-2 align-top'
  return (
    <div className="space-y-2">
      <Source live={live} what="models" />
      <div className="overflow-x-auto">
        <table className="w-full min-w-[22rem] border-collapse border border-slate-300 text-left text-sm">
          <thead className="bg-slate-50 text-xs font-semibold uppercase tracking-wide text-slate-600">
            {saved
              ? <tr><th scope="col" className={head}>Model</th><th scope="col" className={head}>What it does</th><th scope="col" className={head}>Measured</th><th scope="col" className={head}>Licence</th></tr>
              : <tr><th scope="col" className={head}>Model</th><th scope="col" className={head}>File</th><th scope="col" className={head}>Folder</th><th scope="col" className={cn(head, 'text-right')}>Size</th></tr>}
          </thead>
          <tbody>
            {live.models.map((model) => (
              <tr key={`${model.folder}/${model.file}`}>
                <td className={cn(cell, 'font-semibold text-slate-800')}>{model.name}<span className="block font-mono text-[12px] font-normal text-slate-500">{model.folder}/{model.file}</span></td>
                {saved ? (
                  <>
                    <td className={cn(cell, 'text-slate-600')}>{model.role}</td>
                    <td className={cn(cell, 'text-slate-600')}>{model.metrics}</td>
                    <td className={cn(cell, 'text-slate-600')}>{model.licence}</td>
                  </>
                ) : (
                  <>
                    <td className={cn(cell, 'font-mono text-[13px] text-slate-600')}>{model.file}</td>
                    <td className={cn(cell, 'text-slate-600')}>{model.folder}</td>
                    <td className={cn(cell, 'text-right tabular-nums text-slate-600')}>{model.size_mb} MB</td>
                  </>
                )}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  )
}

const METHOD = {
  GET: 'bg-brand-50 text-brand-800',
  POST: 'bg-sky-50 text-sky-800',
  PUT: 'bg-amber-50 text-amber-800',
  PATCH: 'bg-amber-50 text-amber-800',
  DELETE: 'bg-rose-50 text-rose-800',
}
const ACCESS = { public: 'Public', 'signed in': 'Signed in', admin: 'Admin' }

/** "satellite-waste" reads as "Satellite waste". */
function tagLabel(tag) {
  const words = tag.replace(/[-_]+/g, ' ').trim()
  return words.charAt(0).toUpperCase() + words.slice(1)
}

/** An endpoint's description, with `names` in backticks shown as code. */
function Summary({ text }) {
  return text.split(/`([^`]+)`/).map((part, i) => (i % 2 ? <code key={i} className="rounded bg-slate-100 px-1 py-px font-mono text-[12px] text-slate-800">{part}</code> : part))
}

function ApiGroup({ group, shown, onToggle, openKey, onOpen, apiUrl }) {
  const count = group.endpoints.length
  return (
    <section className="border-b border-slate-200 print:break-inside-avoid-page">
      <h4>
        <button
          type="button"
          aria-expanded={shown}
          onClick={onToggle}
          className="group -mx-2 flex w-[calc(100%+1rem)] items-center gap-2.5 rounded-md px-2 py-3 text-left hover:bg-slate-50 focus-visible:outline-2 focus-visible:outline-brand-600 print:pointer-events-none"
        >
          <ChevronRight size={16} aria-hidden="true" className={cn('shrink-0 transition-transform duration-150 print:hidden', shown ? 'rotate-90 text-brand-700' : 'text-slate-500 group-hover:text-slate-700')} />
          <span className="text-sm font-semibold text-slate-900">{tagLabel(group.tag)}</span>
          <span className="ml-auto text-xs font-medium tabular-nums text-slate-500">{count} {count === 1 ? 'endpoint' : 'endpoints'}</span>
        </button>
      </h4>
      <ul className={cn('divide-y divide-slate-100 pb-3 pl-[26px] print:pl-0', shown ? 'block' : 'hidden', 'print:block')}>
        {group.endpoints.map((endpoint) => {
          const key = `${endpoint.method} ${endpoint.path}`
          const open = openKey === key
          return (
            <li key={key} className="py-2.5">
              <button type="button" aria-expanded={open} onClick={() => onOpen(open ? null : key)} className="-mx-2 block w-[calc(100%+1rem)] rounded-md px-2 py-1 text-left hover:bg-slate-50 focus-visible:outline-2 focus-visible:outline-brand-600 print:pointer-events-none">
                <span className="flex flex-wrap items-center gap-x-2.5 gap-y-1">
                  <span className={cn('inline-flex w-14 justify-center rounded-md px-1.5 py-0.5 font-mono text-[11px] font-bold', METHOD[endpoint.method] ?? 'bg-slate-100 text-slate-700')}>{endpoint.method}</span>
                  <code className="min-w-0 break-all font-mono text-[12.5px] text-slate-800">{endpoint.path}</code>
                  <span className="ml-auto flex items-center gap-2">
                    <span className={cn('rounded-full px-2 py-0.5 text-[11px] font-semibold ring-1 ring-inset', endpoint.access === 'public' ? 'bg-brand-50 text-brand-800 ring-brand-200' : 'bg-white text-slate-500 ring-slate-200')}>{ACCESS[endpoint.access] ?? endpoint.access}</span>
                    <span className="text-[11px] font-semibold text-brand-700 print:hidden">{open ? 'Hide example' : 'Example'}</span>
                  </span>
                </span>
                {endpoint.summary && <span className="mt-1 block pl-0 text-[13px] leading-5 text-slate-600 sm:pl-[4.1rem]"><Summary text={endpoint.summary} /></span>}
              </button>
              {open && <EndpointDetail endpoint={endpoint} apiUrl={apiUrl} />}
            </li>
          )
        })}
      </ul>
    </section>
  )
}

/** Every endpoint the server really serves, from its own OpenAPI description, searchable. The public group starts open. */
function Api({ live, apiUrl }) {
  const [query, setQuery] = useState('')
  const [openKey, setOpenKey] = useState(null)
  const [openTags, setOpenTags] = useState(() => new Set(['public']))
  const list = endpointList(live)
  const words = query.toLowerCase().split(/\s+/).filter(Boolean)
  const groups = list.groups
    .map((group) => ({ ...group, endpoints: group.endpoints.filter((e) => words.every((w) => `${e.method} ${e.path} ${e.summary} ${group.tag}`.toLowerCase().includes(w))) }))
    .filter((group) => group.endpoints.length)
  const searching = words.length > 0
  const allOpen = list.groups.every((group) => openTags.has(group.tag))
  const toggle = (tag) => setOpenTags((tags) => {
    const next = new Set(tags)
    if (next.has(tag)) next.delete(tag)
    else next.add(tag)
    return next
  })
  return (
    <div className="space-y-3">
      <p className="text-sm text-slate-600">
        <strong className="font-semibold text-slate-900">{list.total}</strong> endpoints in {list.groups.length} groups, <strong className="font-semibold text-slate-900">{list.open}</strong> of them open to anyone. Open a group to see its endpoints, and an endpoint for a request example in curl, JavaScript or Python.
        {list.saved && <span className="text-slate-500"> Listed from the server&rsquo;s code, as this copy of the page has no server to ask.</span>}
      </p>
      <div className="flex flex-wrap items-center justify-between gap-2 print:hidden">
        <label className="relative block w-full sm:w-72">
          <span className="sr-only">Search the endpoints</span>
          <Search size={15} aria-hidden="true" className="pointer-events-none absolute left-3 top-1/2 -translate-y-1/2 text-slate-400" />
          <input type="search" value={query} onChange={(event) => setQuery(event.target.value)} placeholder="Search endpoints" className="h-9 w-full rounded-lg border border-slate-200 bg-white pl-9 pr-3 text-sm placeholder:text-slate-400 focus:border-brand-500 focus:outline-none" />
        </label>
        {!searching && (
          <button type="button" onClick={() => setOpenTags(allOpen ? new Set() : new Set(list.groups.map((group) => group.tag)))} className="inline-flex items-center gap-1.5 rounded-md px-2 py-1.5 text-sm font-semibold text-brand-700 hover:bg-brand-50 hover:text-brand-800">
            <ChevronsUpDown size={15} aria-hidden="true" />
            {allOpen ? 'Hide all' : 'Show all'}
          </button>
        )}
      </div>
      <div className="border-t border-slate-200">
        {groups.length
          ? groups.map((group) => <ApiGroup key={group.tag} group={group} shown={searching || openTags.has(group.tag)} onToggle={() => toggle(group.tag)} openKey={openKey} onOpen={setOpenKey} apiUrl={apiUrl} />)
          : <p className="px-1 py-3 text-sm text-slate-500">No endpoint matches “{query}”.</p>}
      </div>
    </div>
  )
}

function Avatar({ person, src }) {
  const [failed, setFailed] = useState(false)
  if (src && !failed) {
    return <img src={src} alt={`Photo of ${person.name}`} width={320} height={320} loading="lazy" onError={() => setFailed(true)} className="size-full object-cover" />
  }
  // No photo (or it did not load): the same square, with initials, so the cards stay in line.
  return (
    <div role="img" aria-label={`${person.name}, no photo`} className="grid size-full place-items-center bg-slate-100">
      <span className="text-4xl font-semibold tracking-wide text-slate-400">{initialsOf(person.name)}</span>
    </div>
  )
}

/** "Software Engineer Intern, StreamsTech" reads as a job and a place; a study gets a cap instead of a briefcase. */
function roleParts(role) {
  const text = String(role ?? '').trim()
  const split = text.indexOf(', ')
  const [title, place] = split > 0 ? [text.slice(0, split), text.slice(split + 2)] : [text, '']
  return { title, place, Icon: /\b(msc|bsc|phd|postgraduate|student|graduate)\b/i.test(text) ? GraduationCap : Briefcase }
}

/** The team: the same square photo for everyone, then name, role and email. */
export function TeamGrid({ team, apiUrl }) {
  if (!team?.length) return <p className="text-sm italic text-slate-500">The team has not been added yet.</p>
  return (
    <ul className="grid gap-x-8 gap-y-6 sm:grid-cols-2 xl:grid-cols-4">
      {team.map((person) => {
        const { title, place, Icon } = roleParts(person.role)
        return (
          <li key={person.id} className="print:break-inside-avoid">
            <div className="aspect-square w-full overflow-hidden rounded-lg bg-slate-100"><Avatar person={person} src={photoUrl(apiUrl, person)} /></div>
            <div className="space-y-2 pt-3">
              <p className="text-base font-bold leading-5 text-slate-900">{person.name}</p>
              {title && (
                <p className="flex items-start gap-2 text-[13px] leading-5">
                  <Icon size={15} aria-hidden="true" className="mt-0.5 shrink-0 text-slate-400" />
                  <span className="min-w-0">
                    <span className="block font-medium text-slate-800">{title}</span>
                    {place && <span className="block text-slate-500">{place}</span>}
                  </span>
                </p>
              )}
              {person.email && (
                <a href={`mailto:${person.email}`} className="inline-flex max-w-full items-center gap-2 break-all text-[13px] font-medium text-brand-700 hover:text-brand-900">
                  <Mail size={15} aria-hidden="true" className="shrink-0" />{person.email}
                </a>
              )}
            </div>
          </li>
        )
      })}
    </ul>
  )
}

function StatusTable({ status }) {
  const { results, checkedAt, recheck } = status
  const summary = statusSummary(results)
  return (
    <div id="system-status" className="scroll-mt-24 space-y-2">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <p className="text-xs font-medium text-slate-500">Checked from your browser when this page opened{checkedAt ? `, at ${checkedAt.toLocaleTimeString('en-GB', { hour: '2-digit', minute: '2-digit', second: '2-digit' })}` : ''}. Nothing is stored.</p>
        <button type="button" onClick={recheck} disabled={summary.state === 'checking'} className="inline-flex items-center gap-1.5 rounded-md px-2 py-1 text-xs font-semibold text-brand-700 hover:bg-brand-50 disabled:opacity-50 print:hidden">
          <RefreshCw size={13} aria-hidden="true" className={summary.state === 'checking' ? 'animate-spin' : ''} />Check again
        </button>
      </div>
      <p className={cn('flex items-center gap-2 border-b border-slate-300 pb-2 text-sm font-semibold', STATE_STYLE[summary.state].text)} aria-live="polite">
        <span aria-hidden="true" className={cn('size-2 rounded-full', STATE_STYLE[summary.state].dot)} />{summary.text}
      </p>
      <ul className="divide-y divide-slate-100">
        {Object.values(results).map((service) => {
          const style = STATE_STYLE[service.state]
          return (
            <li key={service.id} className="flex flex-wrap items-center justify-between gap-x-4 gap-y-1 py-3">
              <span className="min-w-0">
                <span className="block text-sm font-semibold text-slate-900">{service.name}</span>
                <span className="block text-xs text-slate-500">{service.detail}</span>
              </span>
              <span className="flex shrink-0 items-center gap-3">
                {service.ms != null && <span className={cn('text-xs tabular-nums', service.ms >= SLOW_MS ? 'font-semibold text-amber-700' : 'text-slate-500')}>{service.ms} ms</span>}
                <span className={cn('inline-flex items-center gap-1.5 text-xs font-semibold', style.text)}><span aria-hidden="true" className={cn('size-1.5 rounded-full', style.dot)} />{style.label}</span>
              </span>
            </li>
          )
        })}
      </ul>
    </div>
  )
}

/** In the editor's preview there is no page-wide check to share, so the block runs its own. */
function SelfCheckingStatus({ apiUrl }) {
  const status = useServiceStatus({ apiUrl })
  return <StatusTable status={status} />
}

/** One of the special ```live:... blocks in a section's text. */
export function LiveBlock({ kind, live, team, apiUrl, status }) {
  if (kind === 'status') return status ? <StatusTable status={status} /> : <SelfCheckingStatus apiUrl={apiUrl} />
  if (kind === 'stats') return <Stats live={live} />
  if (kind === 'activity') return <Activity live={live} />
  if (kind === 'features') return <Features live={live} />
  if (kind === 'models') return <Models live={live} />
  if (kind === 'api') return <Api live={live} apiUrl={apiUrl} />
  if (kind === 'team') return <TeamGrid team={team} apiUrl={apiUrl} />
  return null
}
