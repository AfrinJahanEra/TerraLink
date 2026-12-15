import { CalendarClock, Check, ChevronDown, Download, ExternalLink, FileText, Link2, ListTree, LoaderCircle, Lock, Pencil, Printer, Search, X } from 'lucide-react'
import { useEffect, useMemo, useState } from 'react'
import { Link, useLocation } from 'react-router-dom'
import { Logo } from '@/shared/components/Logo'
import { API_URL } from '@/shared/services/api'
import { cn } from '@/shared/utils/cn'
import { useApp } from '@/store/useApp'
import { GROUPS, groupSections, searchSections, teamToShow, whenText } from './docsModel'
import { buildMarkdown, exportFileName } from './exportMarkdown'
import { Markdown } from './Markdown'
import { useDocsPage } from './useDocsPage'

const REPO = 'https://github.com/AfrinJahanEra/TerraLink'
const DEMO = 'https://terralink-probah.vercel.app'

async function copyText(text) {
  try {
    await navigator.clipboard.writeText(text)
    return true
  } catch {
    return false
  }
}

function downloadText(filename, text) {
  const url = URL.createObjectURL(new Blob([text], { type: 'text/markdown;charset=utf-8' }))
  const link = Object.assign(document.createElement('a'), { href: url, download: filename })
  document.body.append(link)
  link.click()
  link.remove()
  URL.revokeObjectURL(url)
}

/** Which section is under the top of the screen, for the contents list. */
function useActiveSection(ids) {
  const key = ids.join('|')
  const [active, setActive] = useState('')
  useEffect(() => {
    const wanted = key ? key.split('|') : []
    if (!wanted.length || typeof IntersectionObserver === 'undefined') return undefined
    const inView = new Map()
    const observer = new IntersectionObserver(
      (entries) => {
        entries.forEach((entry) => inView.set(entry.target.id, entry.isIntersecting))
        const first = wanted.find((id) => inView.get(id))
        if (first) setActive(first)
      },
      { rootMargin: '-96px 0px -60% 0px' },
    )
    wanted.forEach((id) => {
      const element = document.getElementById(id)
      if (element) observer.observe(element)
    })
    return () => observer.disconnect()
  }, [key])
  return active
}

function Shell({ children }) {
  return (
    <div className="min-h-svh bg-slate-50">
      <header className="border-b border-brand-800 bg-brand-700">
        <div className="mx-auto flex h-14 max-w-[1280px] items-center px-4 sm:px-6">
          <Link to="/" aria-label="TerraLink home"><Logo inverse className="h-8" /></Link>
        </div>
      </header>
      {children}
    </div>
  )
}

function ClosedPage({ notice }) {
  const copy = {
    off: { title: 'This page is not available right now', icon: Lock },
    not_yet: { title: 'This page is not open yet', icon: CalendarClock },
    ended: { title: 'This page has closed', icon: CalendarClock },
  }[notice.state]
  const Icon = copy.icon
  return (
    <Shell>
      <main className="mx-auto grid max-w-md place-items-center px-6 py-24 text-center">
        <span className="grid size-14 place-items-center rounded-2xl bg-brand-50 text-brand-700"><Icon size={26} aria-hidden="true" /></span>
        <h1 className="mt-5 text-xl font-bold text-slate-900">{copy.title}</h1>
        <p className="mt-2 text-sm leading-6 text-slate-600">{notice.message}</p>
        {notice.state === 'not_yet' && notice.opensAt && <p className="mt-3 rounded-lg bg-brand-50 px-3 py-2 text-sm font-semibold text-brand-800">Opens {whenText(notice.opensAt)}</p>}
        {notice.state === 'ended' && notice.closesAt && <p className="mt-3 text-sm text-slate-500">It closed {whenText(notice.closesAt)}.</p>}
        <Link to="/" className="mt-7 inline-flex h-10 items-center rounded-lg bg-brand-700 px-5 text-sm font-semibold text-white hover:bg-brand-800">Go to TerraLink</Link>
      </main>
    </Shell>
  )
}

function Problem({ message, onRetry }) {
  return (
    <Shell>
      <main className="mx-auto max-w-md px-6 py-24 text-center">
        <h1 className="text-lg font-bold text-slate-900">The page could not be loaded</h1>
        <p role="alert" className="mt-2 text-sm text-slate-600">{message}</p>
        <button type="button" onClick={onRetry} className="mt-5 h-10 rounded-lg bg-brand-700 px-5 text-sm font-semibold text-white hover:bg-brand-800">Try again</button>
      </main>
    </Shell>
  )
}

function Contents({ groups, numbers, active, onPick }) {
  return (
    <nav aria-label="Contents" className="space-y-5">
      {groups.map((group) => (
        <div key={group.id}>
          <a href={`#${group.id}`} onClick={onPick} className="text-[11px] font-bold uppercase tracking-wider text-slate-500 hover:text-brand-700">{group.label}</a>
          <ul className="mt-1.5 space-y-0.5">
            {group.sections.map((section) => (
              <li key={section.id}>
                <a
                  href={`#${section.id}`}
                  onClick={onPick}
                  aria-current={active === section.id ? 'location' : undefined}
                  className={cn('flex items-baseline gap-2 rounded-lg px-2.5 py-1.5 text-[13.5px] leading-5 transition', active === section.id ? 'bg-brand-50 font-semibold text-brand-800' : 'text-slate-600 hover:bg-slate-100 hover:text-slate-900')}
                >
                  <span className="w-5 shrink-0 text-right text-[11px] tabular-nums text-slate-400">{numbers[section.id]}</span>
                  <span className="min-w-0">{section.title}</span>
                </a>
              </li>
            ))}
          </ul>
        </div>
      ))}
    </nav>
  )
}

function SectionCard({ section, number, context }) {
  const [copied, setCopied] = useState(false)
  async function copy() {
    if (await copyText(`${window.location.origin}/docs#${section.id}`)) {
      setCopied(true)
      window.setTimeout(() => setCopied(false), 1600)
    }
  }
  return (
    <section id={section.id} aria-labelledby={`${section.id}-title`} className="scroll-mt-24 rounded-2xl border border-slate-200 bg-white p-5 shadow-card sm:p-7 print:break-inside-avoid-page print:border-0 print:p-0 print:shadow-none">
      <header className="flex items-start justify-between gap-3">
        <div className="min-w-0">
          <p className="text-[11px] font-bold uppercase tracking-wider text-brand-700">{section.group === 'pitch' ? 'Pitch' : 'Technical'} · {number}</p>
          <h2 id={`${section.id}-title`} className="mt-0.5 text-2xl font-bold leading-8 tracking-tight text-slate-900">{section.title}</h2>
        </div>
        <button type="button" onClick={copy} aria-label={`Copy a link to “${section.title}”`} title="Copy link to this section" className="grid size-8 shrink-0 place-items-center rounded-lg text-slate-400 transition hover:bg-slate-100 hover:text-brand-700 print:hidden">
          {copied ? <Check size={16} className="text-brand-700" /> : <Link2 size={16} />}
        </button>
      </header>
      <div className="mt-4"><Markdown text={section.body} {...context} /></div>
    </section>
  )
}

function ExportMenu({ onMarkdown, onPrint, onCopy }) {
  const [open, setOpen] = useState(false)
  const [copied, setCopied] = useState(false)
  const item = 'flex w-full items-center gap-2.5 rounded-lg px-3 py-2 text-left text-sm font-medium text-slate-700 hover:bg-slate-100'
  return (
    <div className="relative print:hidden">
      <button type="button" aria-haspopup="menu" aria-expanded={open} onClick={() => setOpen((value) => !value)} className="inline-flex h-9 items-center gap-1.5 rounded-lg border border-white/20 px-3 text-[13px] font-semibold text-white transition hover:bg-white/10">
        <Download size={15} aria-hidden="true" />Export<ChevronDown size={14} aria-hidden="true" />
      </button>
      {open && (
        <>
          <button type="button" aria-label="Close the menu" tabIndex={-1} onClick={() => setOpen(false)} className="fixed inset-0 z-[950] cursor-default" />
          <div role="menu" className="absolute right-0 z-[960] mt-2 w-60 rounded-xl border border-slate-200 bg-white p-1.5 shadow-lg">
            <button type="button" role="menuitem" className={item} onClick={() => { onMarkdown(); setOpen(false) }}><FileText size={16} aria-hidden="true" />Download as Markdown</button>
            <button type="button" role="menuitem" className={item} onClick={() => { setOpen(false); window.setTimeout(onPrint, 50) }}><Printer size={16} aria-hidden="true" />Save as PDF (print)</button>
            <button type="button" role="menuitem" className={item} onClick={async () => { if (await onCopy()) { setCopied(true); window.setTimeout(() => { setCopied(false); setOpen(false) }, 1200) } }}>
              {copied ? <Check size={16} className="text-brand-700" aria-hidden="true" /> : <Link2 size={16} aria-hidden="true" />}{copied ? 'Link copied' : 'Copy link to this page'}
            </button>
          </div>
        </>
      )}
    </div>
  )
}

function Hero({ live }) {
  const running = live.features?.filter((feature) => feature.status === 'live').length
  const chips = [
    live.stats?.sites != null && `${live.stats.sites} water bodies`,
    live.api_total != null && `${live.api_total} API endpoints`,
    live.features && `${running} of ${live.features.length} features running`,
    live.version && `API v${live.version}`,
  ].filter(Boolean)
  return (
    <section className="overflow-hidden rounded-3xl bg-brand-900 px-6 py-9 text-white sm:px-10 sm:py-12 print:rounded-none print:bg-white print:px-0 print:text-slate-900">
      <p className="text-[11px] font-bold uppercase tracking-[0.18em] text-brand-200 print:text-slate-500">Climate resilience and environmental sustainability</p>
      <h1 className="mt-3 text-4xl font-bold tracking-tight sm:text-5xl">TerraLink</h1>
      <p className="mt-3 max-w-2xl text-lg leading-7 text-brand-100 print:text-slate-700">Smarter wetland monitoring and project management: from a satellite signal to a recorded field response, all in one place.</p>
      <p className="mt-4 text-sm text-brand-200 print:text-slate-500">Team MagoByte · Islamic University of Technology (IUT), Bangladesh</p>
      {chips.length > 0 && (
        <ul className="mt-6 flex flex-wrap gap-2">
          {chips.map((chip) => <li key={chip} className="rounded-full bg-white/10 px-3 py-1 text-xs font-semibold text-brand-50 ring-1 ring-inset ring-white/15 print:bg-slate-100 print:text-slate-700 print:ring-slate-200">{chip}</li>)}
        </ul>
      )}
      <div className="mt-7 flex flex-wrap gap-2.5 print:hidden">
        <a href="#pitch" className="inline-flex h-10 items-center rounded-lg bg-white px-5 text-sm font-semibold text-brand-900 hover:bg-brand-50">Pitch deck</a>
        <a href="#technical" className="inline-flex h-10 items-center rounded-lg border border-white/30 px-5 text-sm font-semibold text-white hover:bg-white/10">Technical documentation</a>
        <a href={DEMO} target="_blank" rel="noopener noreferrer" className="inline-flex h-10 items-center gap-1.5 rounded-lg px-3 text-sm font-semibold text-brand-100 hover:text-white">Live demo<ExternalLink size={14} aria-hidden="true" /></a>
      </div>
    </section>
  )
}

function DocsView({ page, canEdit }) {
  const { data } = page
  const location = useLocation()
  const [query, setQuery] = useState('')
  const [menu, setMenu] = useState(false)

  const team = useMemo(() => teamToShow(data.team, page.fallbackTeam), [data.team, page.fallbackTeam])
  const numbers = useMemo(() => {
    const seen = {}
    return Object.fromEntries(data.sections.map((section) => {
      seen[section.group] = (seen[section.group] ?? 0) + 1
      return [section.id, String(seen[section.group]).padStart(2, '0')]
    }))
  }, [data.sections])
  const hits = useMemo(() => searchSections(data.sections, query), [data.sections, query])
  const visible = hits.map((hit) => hit.section)
  const groups = groupSections(visible)
  const active = useActiveSection(visible.map((section) => section.id))
  const searching = query.trim().length > 0
  const context = { live: data.live, team, apiUrl: API_URL }

  useEffect(() => {
    const previous = document.title
    document.title = 'TerraLink: pitch deck and documentation'
    return () => { document.title = previous }
  }, [])

  // A link to one section (/docs#security) lands on it once the page is drawn.
  useEffect(() => {
    if (!location.hash) return
    const target = document.getElementById(decodeURIComponent(location.hash.slice(1)))
    if (target) target.scrollIntoView()
  }, [location.hash])

  const link = `${window.location.origin}/docs`
  const exportMarkdown = () => downloadText(exportFileName(), buildMarkdown({ sections: data.sections, team, live: data.live, link }))

  return (
    <div className="min-h-svh bg-slate-50 text-slate-800">
      <header className="sticky top-0 z-[900] border-b border-brand-800 bg-brand-700 text-white print:hidden">
        <div className="mx-auto flex max-w-[1280px] flex-wrap items-center gap-x-3 gap-y-2 px-4 py-2 sm:px-6">
          <Link to="/" aria-label="TerraLink home" className="flex shrink-0 items-center"><Logo inverse className="h-8" /></Link>
          <span className="hidden text-sm font-semibold text-white/80 md:inline">Pitch and documentation</span>
          <label className="relative order-last block w-full sm:order-none sm:ml-auto sm:w-72">
            <span className="sr-only">Search this page</span>
            <Search size={15} aria-hidden="true" className="pointer-events-none absolute left-3 top-1/2 -translate-y-1/2 text-white/60" />
            <input type="search" value={query} onChange={(event) => setQuery(event.target.value)} placeholder="Search the pitch and the docs" className="h-9 w-full rounded-lg border border-white/20 bg-white/10 pl-9 pr-8 text-sm text-white placeholder:text-white/60 focus:border-white/50 focus:bg-white/15 focus:outline-none" />
            {query && <button type="button" aria-label="Clear the search" onClick={() => setQuery('')} className="absolute right-2 top-1/2 grid size-5 -translate-y-1/2 place-items-center rounded text-white/70 hover:text-white"><X size={14} /></button>}
          </label>
          <div className="ml-auto flex items-center gap-2 sm:ml-0">
            <ExportMenu onMarkdown={exportMarkdown} onPrint={() => window.print()} onCopy={() => copyText(link)} />
            {canEdit && <Link to="/docs/edit" className="inline-flex h-9 items-center gap-1.5 rounded-lg bg-white px-3 text-[13px] font-semibold text-brand-800 hover:bg-brand-50"><Pencil size={14} aria-hidden="true" />Edit</Link>}
            <Link to="/" className="hidden h-9 items-center whitespace-nowrap rounded-lg px-3 text-[13px] font-semibold text-white/80 hover:bg-white/10 hover:text-white sm:inline-flex">Open the app</Link>
          </div>
        </div>
      </header>

      <div className="mx-auto grid max-w-[1280px] gap-8 px-4 py-6 sm:px-6 lg:grid-cols-[15.5rem_minmax(0,1fr)] print:block print:p-0">
        <aside className="hidden lg:block print:hidden">
          <div className="sticky top-24 max-h-[calc(100svh-7rem)] overflow-y-auto pr-1">
            <Contents groups={groups} numbers={numbers} active={active} />
          </div>
        </aside>

        <main className="min-w-0 space-y-6">
          <div className="print:hidden lg:hidden">
            <button type="button" aria-expanded={menu} onClick={() => setMenu((value) => !value)} className="flex h-10 w-full items-center justify-between rounded-xl border border-slate-200 bg-white px-4 text-sm font-semibold text-slate-700 shadow-card">
              <span className="inline-flex items-center gap-2"><ListTree size={16} aria-hidden="true" />Contents</span><ChevronDown size={16} aria-hidden="true" className={cn('transition', menu && 'rotate-180')} />
            </button>
            {menu && <div className="mt-2 rounded-xl border border-slate-200 bg-white p-3 shadow-card"><Contents groups={groups} numbers={numbers} active={active} onPick={() => setMenu(false)} /></div>}
          </div>

          {data.builtIn && (
            <div role="status" className="flex flex-wrap items-center justify-between gap-2 rounded-xl border border-amber-200 bg-amber-50 px-4 py-3 text-sm text-amber-900 print:hidden">
              <p>{page.reason === 'offline' ? 'The TerraLink server could not be reached, so this is the copy that ships with the app.' : 'This is the copy that ships with the app. Connect the TerraLink server and this page also lists the live endpoints, installed models and feature status.'}</p>
              {page.reason === 'offline' && <button type="button" onClick={page.reload} className="h-8 rounded-lg bg-amber-900 px-3 text-xs font-semibold text-white hover:bg-amber-950">Try again</button>}
            </div>
          )}

          <Hero live={data.live} />

          {searching && (
            <section aria-live="polite" className="rounded-2xl border border-brand-200 bg-brand-50/60 p-4 print:hidden">
              <p className="text-sm font-semibold text-brand-900">{hits.length === 0 ? `Nothing matches “${query.trim()}”.` : `${hits.length} ${hits.length === 1 ? 'section matches' : 'sections match'} “${query.trim()}”`}</p>
              {hits.length > 0 && (
                <ul className="mt-2 space-y-1.5">
                  {hits.map(({ section, snippet }) => (
                    <li key={section.id} className="text-sm leading-5">
                      <a href={`#${section.id}`} className="font-semibold text-brand-800 hover:underline">{section.title}</a>
                      {snippet && <span className="text-slate-600"> · {snippet}</span>}
                    </li>
                  ))}
                </ul>
              )}
            </section>
          )}

          {groups.map((group) => (
            <div key={group.id} id={group.id} className="scroll-mt-24 space-y-5">
              <div className="flex items-end justify-between gap-4 border-b border-slate-200 pb-3 pt-4">
                <div><h2 className="text-sm font-bold uppercase tracking-[0.14em] text-brand-700">{group.label}</h2><p className="mt-1 text-sm text-slate-500">{group.blurb}</p></div>
                <span className="text-xs font-medium text-slate-400">{group.sections.length} {group.sections.length === 1 ? 'section' : 'sections'}</span>
              </div>
              {group.sections.map((section) => <SectionCard key={section.id} section={section} number={numbers[section.id]} context={context} />)}
            </div>
          ))}

          <footer className="space-y-1 border-t border-slate-200 pt-5 pb-10 text-xs leading-5 text-slate-500">
            <p>Live numbers read {whenText(data.live.generated_at)}. Everything marked live on this page comes from the running system, not from text.</p>
            <p>
              <a href={REPO} target="_blank" rel="noopener noreferrer" className="font-medium text-brand-700 hover:underline">Source code on GitHub</a>
              {' · '}
              {GROUPS.map((group) => <a key={group.id} href={`#${group.id}`} className="font-medium text-brand-700 hover:underline">{group.label}{group.id === 'pitch' ? ' · ' : ''}</a>)}
            </p>
          </footer>
        </main>
      </div>
    </div>
  )
}

/** The public documentation page: a pitch deck and the technical documents, open to anyone while the admin has it on. */
export function DocsPage() {
  const page = useDocsPage()
  const { can } = useApp()
  if (page.status === 'loading') return <Shell><div role="status" className="grid place-items-center py-32 text-brand-700"><LoaderCircle className="animate-spin" aria-label="Loading" /></div></Shell>
  if (page.status === 'closed') return <ClosedPage notice={page.closed} />
  if (page.status === 'error') return <Problem message={page.message} onRetry={page.reload} />
  return <DocsView page={page} canEdit={can('docs.manage')} />
}
