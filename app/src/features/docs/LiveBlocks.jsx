import { Mail, Search } from 'lucide-react'
import { useState } from 'react'
import { cn } from '@/shared/utils/cn'
import { STAT_LABELS, initialsOf, photoUrl } from './docsModel'

const card = 'rounded-2xl border border-slate-200 bg-white shadow-card'

function Unavailable({ what }) {
  return (
    <p className="rounded-xl border border-dashed border-slate-300 bg-slate-50 px-4 py-3 text-sm text-slate-600">
      {what} come from the running TerraLink server. This copy of the page has no server to ask, so it is not shown here.
    </p>
  )
}

/** Counts read from the database when the page opened. Only counts the server sent, and only ones we have a name for. */
function Stats({ live }) {
  const entries = Object.entries(live?.stats ?? {}).filter(([key]) => STAT_LABELS[key])
  if (!entries.length) return <Unavailable what="The live numbers" />
  return (
    <div>
      <dl className="grid grid-cols-2 gap-3 sm:grid-cols-3 lg:grid-cols-5">
        {entries.map(([key, count]) => (
          <div key={key} className={cn(card, 'px-4 py-3.5 print:break-inside-avoid')}>
            <dd className="text-3xl font-bold tabular-nums text-brand-800">{Number(count).toLocaleString('en')}</dd>
            <dt className="mt-0.5 text-[13px] font-medium leading-4 text-slate-600">{STAT_LABELS[key]}</dt>
          </div>
        ))}
      </dl>
    </div>
  )
}

function Features({ live }) {
  if (!live?.features) return <Unavailable what="The feature status" />
  const running = live.features.filter((feature) => feature.status === 'live').length
  return (
    <div className={cn(card, 'overflow-hidden')}>
      <p className="border-b border-slate-100 bg-slate-50 px-4 py-2.5 text-xs font-semibold text-slate-600">{running} of {live.features.length} running on this server right now</p>
      <ul className="divide-y divide-slate-100">
        {live.features.map((feature) => (
          <li key={feature.name} className="flex flex-wrap items-center justify-between gap-x-4 gap-y-1 px-4 py-3">
            <span className="min-w-0">
              <span className="block text-sm font-semibold text-slate-900">{feature.name}</span>
              <span className="block text-xs text-slate-500">{feature.detail}</span>
            </span>
            <span className={cn('inline-flex items-center gap-1.5 rounded-full px-2.5 py-1 text-xs font-semibold ring-1 ring-inset', feature.status === 'live' ? 'bg-brand-50 text-brand-800 ring-brand-200' : 'bg-slate-50 text-slate-500 ring-slate-200')}>
              <span aria-hidden="true" className={cn('size-1.5 rounded-full', feature.status === 'live' ? 'bg-brand-600' : 'bg-slate-400')} />
              {feature.status === 'live' ? 'Live' : 'Not set up'}
            </span>
          </li>
        ))}
      </ul>
    </div>
  )
}

function Models({ live }) {
  if (!live?.models) return <Unavailable what="The installed model files" />
  if (!live.models.length) return <p className="rounded-xl border border-dashed border-slate-300 bg-slate-50 px-4 py-3 text-sm text-slate-600">No ONNX model files are installed on this server, so the AI checks are off here.</p>
  return (
    <div className="overflow-x-auto rounded-xl border border-slate-200">
      <table className="w-full min-w-[22rem] border-collapse text-left text-sm">
        <thead className="bg-slate-50 text-xs font-semibold uppercase tracking-wide text-slate-500">
          <tr><th scope="col" className="px-3 py-2">Model</th><th scope="col" className="px-3 py-2">File</th><th scope="col" className="px-3 py-2">Folder</th><th scope="col" className="px-3 py-2 text-right">Size</th></tr>
        </thead>
        <tbody>
          {live.models.map((model) => (
            <tr key={`${model.folder}/${model.file}`} className="border-t border-slate-100">
              <td className="px-3 py-2 font-semibold text-slate-800">{model.name}</td>
              <td className="px-3 py-2 font-mono text-[13px] text-slate-600">{model.file}</td>
              <td className="px-3 py-2 text-slate-600">{model.folder}</td>
              <td className="px-3 py-2 text-right tabular-nums text-slate-600">{model.size_mb} MB</td>
            </tr>
          ))}
        </tbody>
      </table>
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

function ApiGroup({ group, forceOpen }) {
  const [open, setOpen] = useState(false)
  const shown = open || forceOpen
  return (
    <section className={cn(card, 'overflow-hidden print:break-inside-avoid-page')}>
      <h4>
        <button type="button" aria-expanded={shown} onClick={() => setOpen((value) => !value)} className="flex w-full items-center justify-between gap-3 px-4 py-3 text-left hover:bg-slate-50 print:pointer-events-none">
          <span className="text-sm font-bold capitalize text-slate-900">{group.tag}</span>
          <span className="text-xs font-medium text-slate-500">{group.endpoints.length} {group.endpoints.length === 1 ? 'endpoint' : 'endpoints'}</span>
        </button>
      </h4>
      <ul className={cn('divide-y divide-slate-100 border-t border-slate-100', shown ? 'block' : 'hidden', 'print:block')}>
        {group.endpoints.map((endpoint) => (
          <li key={`${endpoint.method} ${endpoint.path}`} className="px-4 py-2.5">
            <div className="flex flex-wrap items-center gap-x-2.5 gap-y-1">
              <span className={cn('inline-flex w-14 justify-center rounded-md px-1.5 py-0.5 font-mono text-[11px] font-bold', METHOD[endpoint.method] ?? 'bg-slate-100 text-slate-700')}>{endpoint.method}</span>
              <code className="min-w-0 break-all font-mono text-[12.5px] text-slate-800">{endpoint.path}</code>
              <span className={cn('ml-auto rounded-full px-2 py-0.5 text-[11px] font-semibold ring-1 ring-inset', endpoint.access === 'public' ? 'bg-brand-50 text-brand-800 ring-brand-200' : 'bg-white text-slate-500 ring-slate-200')}>{ACCESS[endpoint.access] ?? endpoint.access}</span>
            </div>
            {endpoint.summary && <p className="mt-1 pl-0 text-[13px] leading-5 text-slate-600 sm:pl-[4.1rem]">{endpoint.summary}</p>}
          </li>
        ))}
      </ul>
    </section>
  )
}

/** Every endpoint the server really serves, from its own OpenAPI description, searchable. */
function Api({ live }) {
  const [query, setQuery] = useState('')
  if (!live?.api) return <Unavailable what="The list of endpoints" />
  const words = query.toLowerCase().split(/\s+/).filter(Boolean)
  const groups = live.api
    .map((group) => ({ ...group, endpoints: group.endpoints.filter((e) => words.every((w) => `${e.method} ${e.path} ${e.summary} ${group.tag}`.toLowerCase().includes(w))) }))
    .filter((group) => group.endpoints.length)
  return (
    <div className="space-y-3">
      <div className="flex flex-wrap items-center justify-between gap-2 print:hidden">
        <p className="text-sm text-slate-600"><strong className="font-semibold text-slate-900">{live.api_total}</strong> endpoints, <strong className="font-semibold text-slate-900">{live.api_public}</strong> of them open to anyone.</p>
        <label className="relative block w-full sm:w-64">
          <span className="sr-only">Search the endpoints</span>
          <Search size={15} aria-hidden="true" className="pointer-events-none absolute left-3 top-1/2 -translate-y-1/2 text-slate-400" />
          <input type="search" value={query} onChange={(event) => setQuery(event.target.value)} placeholder="Search endpoints" className="h-9 w-full rounded-lg border border-slate-200 bg-white pl-9 pr-3 text-sm placeholder:text-slate-400 focus:border-brand-500 focus:outline-none" />
        </label>
      </div>
      {groups.length ? groups.map((group) => <ApiGroup key={group.tag} group={group} forceOpen={words.length > 0} />) : <p className="px-1 text-sm text-slate-500">No endpoint matches “{query}”.</p>}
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
    <div role="img" aria-label={`${person.name}, no photo`} className="grid size-full place-items-center bg-gradient-to-br from-brand-100 to-brand-200">
      <span className="text-5xl font-bold tracking-wide text-brand-800">{initialsOf(person.name)}</span>
    </div>
  )
}

/** The team: one card each with the same square photo, name, role and email. */
export function TeamGrid({ team, apiUrl }) {
  if (!team?.length) return <p className="rounded-xl border border-dashed border-slate-300 bg-slate-50 px-4 py-3 text-sm text-slate-600">The team has not been added yet.</p>
  return (
    <ul className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
      {team.map((person) => (
        <li key={person.id} className={cn(card, 'overflow-hidden print:break-inside-avoid')}>
          <div className="aspect-square w-full bg-brand-50"><Avatar person={person} src={photoUrl(apiUrl, person)} /></div>
          <div className="space-y-1 px-4 py-3.5">
            <p className="text-base font-bold leading-5 text-slate-900">{person.name}</p>
            <p className="text-sm text-slate-600">{person.role}</p>
            {person.email && (
              <a href={`mailto:${person.email}`} className="mt-1 inline-flex max-w-full items-center gap-1.5 break-all text-[13px] font-medium text-brand-700 hover:text-brand-900">
                <Mail size={14} aria-hidden="true" className="shrink-0" />{person.email}
              </a>
            )}
          </div>
        </li>
      ))}
    </ul>
  )
}

/** One of the special ```live:... blocks in a section's text. */
export function LiveBlock({ kind, live, team, apiUrl }) {
  if (kind === 'stats') return <Stats live={live} />
  if (kind === 'features') return <Features live={live} />
  if (kind === 'models') return <Models live={live} />
  if (kind === 'api') return <Api live={live} />
  if (kind === 'team') return <TeamGrid team={team} apiUrl={apiUrl} />
  return null
}
