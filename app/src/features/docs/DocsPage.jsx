import { ArrowRight, CalendarClock, Check, ChevronDown, Clock, Code2, Download, ExternalLink, FileText, GitBranch, Link2, ListTree, LoaderCircle, Lock, Pencil, Presentation, Printer, Search, X } from 'lucide-react'
import { useCallback, useEffect, useMemo, useRef, useState } from 'react'
import { Link, useLocation, useSearchParams } from 'react-router-dom'
import { Logo } from '@/shared/components/Logo'
import { API_URL } from '@/shared/services/api'
import { cn } from '@/shared/utils/cn'
import { useApp } from '@/store/useApp'
import { GROUPS, assetUrl, featureSummary, statusSummary, groupSections, nextSections, partsSummary, readingMinutes, searchSections, teamToShow, whenText } from './docsModel'
import { buildMarkdown, exportFileName } from './exportMarkdown'
import { Markdown } from './Markdown'
import { PresentMode } from './PresentMode'
import { STATE_STYLE } from './statusStyle'
import { useServiceStatus } from './useServiceStatus'
import { useDocsPage } from './useDocsPage'

const REPO = 'https://github.com/AfrinJahanEra/TerraLink'
const DEMO = 'https://terralink-probah.vercel.app'
const CHANGE_MAP = `${import.meta.env.BASE_URL}atlas/dhaka/change-1984-2021.png`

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
    <div className="min-h-svh bg-white">
      <header className="border-b border-brand-800 bg-brand-700">
        <div className="flex h-14 items-center px-4 sm:px-6">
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
    <nav aria-label="Contents" className="space-y-7">
      {groups.map((group) => (
        <div key={group.id}>
          <a href={`#${group.id}`} onClick={onPick} className="block text-[11px] font-bold uppercase tracking-wider text-slate-400 hover:text-brand-700">{group.label}</a>
          <ul className="mt-2.5 border-l border-slate-200">
            {group.sections.map((section) => {
              const here = active === section.id
              return (
                <li key={section.id}>
                  <a
                    href={`#${section.id}`}
                    onClick={onPick}
                    aria-current={here ? 'location' : undefined}
                    className={cn('-ml-px flex items-baseline gap-2.5 border-l-2 py-[5px] pl-3.5 pr-2 text-[13.5px] leading-5 transition-colors', here ? 'border-brand-700 font-semibold text-slate-900' : 'border-transparent text-slate-500 hover:border-slate-300 hover:text-slate-900')}
                  >
                    <span className={cn('w-4 shrink-0 text-[11px] tabular-nums', here ? 'text-brand-700' : 'text-slate-500')}>{numbers[section.id]}</span>
                    <span className="min-w-0">{section.title}</span>
                  </a>
                </li>
              )
            })}
          </ul>
        </div>
      ))}
    </nav>
  )
}

/** The contents down the left: fixed under the header, scrolling on its own, and keeping the section you are in in view. */
function Sidebar({ groups, numbers, active }) {
  const box = useRef(null)
  useEffect(() => {
    const list = box.current
    const link = list?.querySelector('[aria-current="location"]')
    if (!list || !link) return
    const margin = 48
    const top = link.offsetTop
    const bottom = top + link.offsetHeight
    if (top < list.scrollTop + margin) list.scrollTo({ top: Math.max(0, top - margin), behavior: 'smooth' })
    else if (bottom > list.scrollTop + list.clientHeight - margin) list.scrollTo({ top: bottom - list.clientHeight + margin, behavior: 'smooth' })
  }, [active])
  return (
    <aside className="hidden border-r border-slate-200 lg:block print:hidden">
      <div ref={box} className="sticky top-[53px] h-[calc(100svh-53px)] overflow-y-auto overscroll-contain px-6 py-7 [scrollbar-color:transparent_transparent] [scrollbar-width:thin] hover:[scrollbar-color:#cbd5e1_transparent]">
        <Contents groups={groups} numbers={numbers} active={active} />
      </div>
    </aside>
  )
}

/** At the end of a section: the one to read next, so a reader can go straight through without the contents list. */
function NextLink({ next }) {
  if (!next) return null
  return (
    <a href={`#${next.id}`} className="group mt-8 flex items-center justify-between gap-4 rounded-xl border border-slate-200 px-4 py-3 transition hover:border-brand-300 hover:bg-brand-50/40 print:hidden">
      <span className="min-w-0">
        <span className="block text-[11px] font-semibold uppercase tracking-wider text-slate-400">{next.newPart ? `Next part · ${next.newPart}` : 'Next'}</span>
        <span className="block truncate text-sm font-semibold text-slate-900 group-hover:text-brand-800">{next.title}</span>
      </span>
      <ArrowRight size={18} aria-hidden="true" className="shrink-0 text-slate-400 transition group-hover:translate-x-0.5 group-hover:text-brand-700" />
    </a>
  )
}

function SectionCard({ section, number, context, next }) {
  const [copied, setCopied] = useState(false)
  async function copy() {
    if (await copyText(`${window.location.origin}/docs#${section.id}`)) {
      setCopied(true)
      window.setTimeout(() => setCopied(false), 1600)
    }
  }
  return (
    <section id={section.id} aria-labelledby={`${section.id}-title`} className="scroll-mt-24 py-8 print:break-inside-avoid-page">
      <header className="flex items-baseline gap-3">
        <span aria-hidden="true" className="shrink-0 text-sm font-semibold tabular-nums text-slate-400">{number}</span>
        <h2 id={`${section.id}-title`} className="min-w-0 flex-1 text-[22px] font-bold leading-7 tracking-tight text-slate-900 sm:text-2xl sm:leading-8">{section.title}</h2>
        <span className="hidden shrink-0 items-center gap-1 text-xs font-medium text-slate-400 sm:inline-flex print:hidden"><Clock size={13} aria-hidden="true" />{readingMinutes(section.body)} min read</span>
        <button type="button" onClick={copy} aria-label={`Copy a link to “${section.title}”`} title="Copy link to this section" className="grid size-8 shrink-0 place-items-center rounded-lg text-slate-400 transition hover:bg-slate-100 hover:text-brand-700 print:hidden">
          {copied ? <Check size={16} className="text-brand-700" /> : <Link2 size={16} />}
        </button>
      </header>
      <div className="mt-6"><Markdown text={section.body} {...context} /></div>
      <NextLink next={next} />
    </section>
  )
}

function ChapterBanner({ group, index }) {
  return (
    <header className="border-b border-slate-200 pb-4">
      <p className="text-xs font-semibold uppercase tracking-wider text-slate-500">Part {index + 1}</p>
      <h2 className="mt-1 text-2xl font-bold tracking-tight text-slate-900">{group.label}</h2>
      <p className="mt-1 text-sm text-slate-500">{group.blurb}</p>
    </header>
  )
}

/** A thin bar under the header that fills as the reader scrolls down the page. */
function ReadingProgress() {
  const [done, setDone] = useState(0)
  useEffect(() => {
    let frame = 0
    const measure = () => {
      frame = 0
      const page = document.documentElement
      const room = page.scrollHeight - page.clientHeight
      setDone(room > 0 ? Math.min(1, page.scrollTop / room) : 0)
    }
    const onScroll = () => { if (!frame) frame = window.requestAnimationFrame(measure) }
    measure()
    window.addEventListener('scroll', onScroll, { passive: true })
    window.addEventListener('resize', onScroll)
    return () => {
      window.removeEventListener('scroll', onScroll)
      window.removeEventListener('resize', onScroll)
      if (frame) window.cancelAnimationFrame(frame)
    }
  }, [])
  return (
    <div aria-hidden="true" className="absolute inset-x-0 bottom-0 h-0.5">
      <div className="h-full origin-left bg-white/70" style={{ transform: `scaleX(${done})` }} />
    </div>
  )
}

/** The services the page relies on, in one line, in the header. It links to the full list in the Performance section. */
function StatusPill({ status }) {
  const summary = statusSummary(status.results)
  const style = STATE_STYLE[summary.state]
  return (
    <a href="#system-status" title="Checked from your browser when this page opened" className="hidden h-9 items-center gap-2 rounded-lg px-2.5 text-[13px] font-semibold text-white/85 transition hover:bg-white/10 hover:text-white md:inline-flex print:hidden">
      <span aria-hidden="true" className={cn('size-2 rounded-full ring-2 ring-white/30', style.dot)} />
      <span aria-live="polite">{summary.text}</span>
    </a>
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

const PART_ICON = { pitch: Presentation, technical: Code2 }
const PART_FOR = { pitch: 'For investors, partners and judges', technical: 'For engineers and technical reviewers' }

/** The two ways into the page: the pitch for someone deciding, the documentation for someone checking how it is built. */
function WaysIn({ parts, onPresent }) {
  return (
    <div className="mt-6 grid gap-3 sm:grid-cols-2 print:hidden">
      {parts.map((part) => {
        const Icon = PART_ICON[part.id] ?? FileText
        return (
          <div key={part.id} className="flex flex-col rounded-xl border border-slate-200 bg-white p-4 shadow-card transition hover:border-brand-300">
            <span className="flex items-center gap-2.5">
              <span className="grid size-9 place-items-center rounded-lg bg-brand-50 text-brand-700"><Icon size={18} aria-hidden="true" /></span>
              <span className="min-w-0">
                <span className="block text-[15px] font-bold text-slate-900">{part.label}</span>
                <span className="block text-xs text-slate-500">{PART_FOR[part.id]}</span>
              </span>
            </span>
            <span className="mt-3 flex-1 text-[13px] leading-5 text-slate-600">{part.blurb}</span>
            <span className="mt-2 inline-flex items-center gap-1.5 text-xs font-medium text-slate-500"><Clock size={13} aria-hidden="true" />{part.count} sections · {part.minutes} min read</span>
            <span className="mt-3 flex flex-wrap items-center gap-2">
              <a href={`#${part.id}`} className="group inline-flex h-9 items-center gap-1.5 rounded-lg bg-brand-700 px-3.5 text-[13px] font-semibold text-white hover:bg-brand-800">
                Start reading<ArrowRight size={14} aria-hidden="true" className="transition group-hover:translate-x-0.5" />
              </a>
              {part.id === 'pitch' && (
                <button type="button" onClick={onPresent} className="inline-flex h-9 items-center gap-1.5 rounded-lg border border-slate-300 px-3.5 text-[13px] font-semibold text-slate-700 hover:bg-slate-50">
                  <Presentation size={14} aria-hidden="true" />Present as slides
                </button>
              )}
            </span>
          </div>
        )
      })}
    </div>
  )
}

/** A real screen of the product under the hero, in a browser frame, cut off at the bottom; the rest are in the gallery. */
function ProductShot() {
  return (
    <figure className="mt-10 print:hidden">
      <div className="overflow-hidden rounded-xl border border-slate-200 bg-white shadow-[0_24px_60px_-30px_rgba(15,23,42,0.35)]">
        <div aria-hidden="true" className="flex items-center gap-1.5 border-b border-slate-200 bg-slate-50 px-3 py-2">
          <span className="size-2.5 rounded-full bg-slate-300" /><span className="size-2.5 rounded-full bg-slate-300" /><span className="size-2.5 rounded-full bg-slate-300" />
          <span className="ml-3 truncate rounded-md bg-white px-3 py-0.5 text-[11px] text-slate-500 ring-1 ring-slate-200">terralink-probah.vercel.app/community</span>
        </div>
        <div className="relative max-h-[26rem] overflow-hidden">
          <img src={assetUrl('/docs/screens/01-reports.jpg')} alt="The Reports page: the project manager's queue of resident reports, with one report open showing its lake photo, place, reporter and review form." width={1600} height={1000} className="block h-auto w-full" />
          <div aria-hidden="true" className="pointer-events-none absolute inset-x-0 bottom-0 h-24 bg-gradient-to-t from-white to-transparent" />
        </div>
      </div>
      <figcaption className="mt-3 flex flex-wrap items-center justify-between gap-2 text-xs text-slate-500">
        <span>The project manager&rsquo;s queue of resident reports, from the demo.</span>
        <a href="#product-demo" className="inline-flex items-center gap-1 font-semibold text-brand-700 hover:text-brand-900">See every screen<ArrowRight size={13} aria-hidden="true" /></a>
      </figcaption>
    </figure>
  )
}

function Hero({ live, parts, onPresent }) {
  const features = featureSummary(live)
  const chips = [
    live.stats?.sites != null && `${live.stats.sites} water bodies`,
    live.api_total != null && `${live.api_total} API endpoints`,
    features && `${features.text}`,
    live.version && `API v${live.version}`,
  ].filter(Boolean)
  return (
    <section>
      <div className="grid items-center gap-8 py-4 sm:py-6 md:grid-cols-[minmax(0,1fr)_14rem] xl:grid-cols-[minmax(0,1fr)_17rem] print:block print:px-0">
        <div className="min-w-0">
          <p className="text-xs font-semibold uppercase tracking-wider text-slate-500">Climate resilience and environmental sustainability</p>
          <h1 className="mt-2 text-4xl font-bold tracking-tight text-slate-900 sm:text-5xl">TerraLink</h1>
          <p className="mt-3 text-lg leading-7 text-slate-600">Smarter wetland monitoring and project management: from a satellite signal to a recorded field response, all in one place.</p>
          <p className="mt-3 text-sm text-slate-500">Team MagoByte · Islamic University of Technology (IUT), Bangladesh</p>
          {chips.length > 0 && (
            <ul className="mt-5 flex flex-wrap gap-2">
              {chips.map((chip) => <li key={chip} className="rounded-full bg-slate-100 px-3 py-1 text-xs font-medium text-slate-600">{chip}</li>)}
            </ul>
          )}
          <WaysIn parts={parts} onPresent={onPresent} />
          <p className="mt-4 text-sm print:hidden">
            <a href={DEMO} target="_blank" rel="noopener noreferrer" className="inline-flex items-center gap-1.5 font-semibold text-brand-700 hover:text-brand-900">Or try the live demo<ExternalLink size={14} aria-hidden="true" /></a>
          </p>
        </div>
        <figure className="hidden md:block print:hidden">
          <img src={CHANGE_MAP} alt="Map of the area around Dhaka: orange marks the water lost between 1984 and 2021, cyan the little that was gained." width={758} height={900} className="h-auto w-full" />
          <figcaption className="mt-3 space-y-1 text-xs text-slate-600">
            <p className="flex items-center justify-between gap-3"><span className="inline-flex items-center gap-2"><span aria-hidden="true" className="size-2.5 rounded-sm bg-[#f97316]" />Water lost</span><span className="font-semibold tabular-nums text-slate-900">167 km²</span></p>
            <p className="flex items-center justify-between gap-3"><span className="inline-flex items-center gap-2"><span aria-hidden="true" className="size-2.5 rounded-sm bg-[#06b6d4]" />Water gained</span><span className="font-semibold tabular-nums text-slate-900">3.8 km²</span></p>
            <p className="pt-1 text-[11px] leading-4 text-slate-500">Around Dhaka, 1984 to 2021. JRC Global Surface Water.</p>
          </figcaption>
        </figure>
      </div>
      <ProductShot />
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
  const visible = useMemo(() => hits.map((hit) => hit.section), [hits])
  const groups = useMemo(() => groupSections(visible), [visible])
  const active = useActiveSection(visible.map((section) => section.id))
  const searching = query.trim().length > 0
  const parts = useMemo(() => partsSummary(data.sections), [data.sections])
  const pitch = useMemo(() => data.sections.filter((section) => section.group === 'pitch'), [data.sections])

  // Presenting lives in the address (/docs?present=market), so a slide can be shared and a reload stays on it.
  const [params, setParams] = useSearchParams()
  const presenting = params.get('present')
  const setSlide = useCallback((id) => setParams((current) => {
    const next = new URLSearchParams(current)
    if (id) next.set('present', id)
    else next.delete('present')
    return next
  }, { replace: true }), [setParams])
  const present = useCallback(() => setSlide('title'), [setSlide])
  const stopPresenting = useCallback(() => setSlide(null), [setSlide])
  const following = useMemo(() => nextSections(groups.flatMap((group) => group.sections)), [groups])
  const status = useServiceStatus({ apiUrl: API_URL })
  const context = { live: data.live, team, apiUrl: API_URL, status }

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
    <div className="min-h-svh bg-white text-slate-800">
      <header className="sticky top-0 z-[900] border-b border-brand-800 bg-brand-700 text-white print:hidden">
        <ReadingProgress />
        <div className="flex flex-wrap items-center gap-x-3 gap-y-2 px-4 py-2 sm:px-6">
          <Link to="/" aria-label="TerraLink home" className="flex shrink-0 items-center"><Logo inverse className="h-8" /></Link>
          <span className="hidden text-sm font-semibold text-white/80 md:inline">Pitch and documentation</span>
          <label className="relative order-last block w-full sm:order-none sm:ml-auto sm:w-72">
            <span className="sr-only">Search this page</span>
            <Search size={15} aria-hidden="true" className="pointer-events-none absolute left-3 top-1/2 -translate-y-1/2 text-white/60" />
            <input type="search" value={query} onChange={(event) => setQuery(event.target.value)} placeholder="Search the pitch and the docs" className="h-9 w-full rounded-lg border border-white/20 bg-white/10 pl-9 pr-8 text-sm text-white placeholder:text-white/60 focus:border-white/50 focus:bg-white/15 focus:outline-none" />
            {query && <button type="button" aria-label="Clear the search" onClick={() => setQuery('')} className="absolute right-2 top-1/2 grid size-5 -translate-y-1/2 place-items-center rounded text-white/70 hover:text-white"><X size={14} /></button>}
          </label>
          <div className="ml-auto flex items-center gap-2 sm:ml-0">
            <StatusPill status={status} />
            <button type="button" onClick={present} className="inline-flex h-9 items-center gap-1.5 rounded-lg border border-white/20 px-3 text-[13px] font-semibold text-white transition hover:bg-white/10 print:hidden">
              <Presentation size={15} aria-hidden="true" /><span className="hidden sm:inline">Present</span>
            </button>
            <ExportMenu onMarkdown={exportMarkdown} onPrint={() => window.print()} onCopy={() => copyText(link)} />
            {canEdit && <Link to="/docs/edit" className="inline-flex h-9 items-center gap-1.5 rounded-lg bg-white px-3 text-[13px] font-semibold text-brand-800 hover:bg-brand-50"><Pencil size={14} aria-hidden="true" />Edit</Link>}
            <Link to="/" className="hidden h-9 items-center whitespace-nowrap rounded-lg px-3 text-[13px] font-semibold text-white/80 hover:bg-white/10 hover:text-white sm:inline-flex">Open the app</Link>
          </div>
        </div>
      </header>

      <div className="grid lg:grid-cols-[17rem_minmax(0,1fr)] print:block">
        <Sidebar groups={groups} numbers={numbers} active={active} />

        <main className="min-w-0 space-y-6 px-4 py-6 sm:px-6 lg:px-10 print:p-0">
          <div className="print:hidden lg:hidden">
            <button type="button" aria-expanded={menu} onClick={() => setMenu((value) => !value)} className="flex h-10 w-full items-center justify-between rounded-xl border border-slate-200 bg-white px-4 text-sm font-semibold text-slate-700 shadow-card">
              <span className="inline-flex items-center gap-2"><ListTree size={16} aria-hidden="true" />Contents</span><ChevronDown size={16} aria-hidden="true" className={cn('transition', menu && 'rotate-180')} />
            </button>
            {menu && <div className="mt-2 rounded-xl border border-slate-200 bg-white p-3 shadow-card"><Contents groups={groups} numbers={numbers} active={active} onPick={() => setMenu(false)} /></div>}
          </div>

          {/* Only a real problem gets a warning. The demo build without a server is normal: its saved facts are labelled where they show. */}
          {data.builtIn && page.reason === 'offline' && (
            <div role="status" className="flex flex-wrap items-center gap-x-3 gap-y-1 text-sm text-amber-800 print:hidden">
              <p>The TerraLink server could not be reached, so this is the copy that ships with the app, with facts saved {whenText(data.live.saved_at)}.</p>
              <button type="button" onClick={page.reload} className="font-semibold text-brand-700 underline underline-offset-2 hover:text-brand-900">Try again</button>
            </div>
          )}

          <Hero live={data.live} parts={parts} onPresent={present} />

          {searching && (
            <section aria-live="polite" className="border-b border-slate-200 pb-4 print:hidden">
              <p className="text-sm font-semibold text-slate-900">{hits.length === 0 ? `Nothing matches “${query.trim()}”.` : `${hits.length} ${hits.length === 1 ? 'section matches' : 'sections match'} “${query.trim()}”`}</p>
              {hits.length > 0 && (
                <ul className="mt-2 space-y-1.5">
                  {hits.map(({ section, snippet }) => (
                    <li key={section.id} className="text-sm leading-5">
                      <a href={`#${section.id}`} className="font-semibold text-brand-700 hover:underline">{section.title}</a>
                      {snippet && <span className="text-slate-600"> · {snippet}</span>}
                    </li>
                  ))}
                </ul>
              )}
            </section>
          )}

          {groups.map((group) => (
            <div key={group.id} id={group.id} className="scroll-mt-24 pt-6 [&>section+section]:border-t [&>section+section]:border-slate-200">
              <ChapterBanner group={group} index={GROUPS.findIndex((g) => g.id === group.id)} />
              {group.sections.map((section) => <SectionCard key={section.id} section={section} number={numbers[section.id]} context={context} next={following[section.id]} />)}
            </div>
          ))}

        </main>
      </div>

      {presenting != null && pitch.length > 0 && <PresentMode sections={pitch} startId={presenting} context={context} onMove={setSlide} onClose={stopPresenting} />}

      <footer className="mt-10 border-t border-slate-200 bg-white text-slate-600 print:mt-6">
        <div className="grid gap-8 px-4 py-8 sm:px-6 md:grid-cols-[minmax(0,1fr)_auto] print:hidden">
          <div className="max-w-md">
            <Logo className="h-8" />
            <p className="mt-2 text-xs text-slate-500">Team MagoByte · Islamic University of Technology (IUT)</p>
          </div>
          <nav aria-label="More from TerraLink" className="grid grid-cols-2 gap-x-10 gap-y-2 text-sm font-medium">
            {GROUPS.map((group) => <a key={group.id} href={`#${group.id}`} className="text-slate-600 hover:text-brand-700">{group.label}</a>)}
            <a href={DEMO} target="_blank" rel="noopener noreferrer" className="inline-flex items-center gap-1.5 text-slate-600 hover:text-brand-700">Live demo<ExternalLink size={13} aria-hidden="true" /></a>
            <a href={REPO} target="_blank" rel="noopener noreferrer" className="inline-flex items-center gap-1.5 text-slate-600 hover:text-brand-700"><GitBranch size={14} aria-hidden="true" />Source code</a>
            <Link to="/" className="text-slate-600 hover:text-brand-700">Open the app</Link>
          </nav>
        </div>
        <div className="border-t border-slate-100">
          <p className="px-4 py-4 text-xs leading-5 text-slate-500 sm:px-6 print:px-0">
            {data.live.saved_at
              ? <>{page.reason === 'offline' ? 'The TerraLink server could not be reached.' : 'This is the demo build, with no TerraLink server behind it.'} Counts come from the demo workspace in your browser; the feature status, models and endpoints were saved from the code {whenText(data.live.saved_at)}{data.live.commit ? <> (commit <code className="font-mono">{data.live.commit}</code>)</> : null}.</>
              : <>Live numbers read {whenText(data.live.generated_at)}. Everything marked live on this page comes from the running system, not from text.</>}
          </p>
        </div>
      </footer>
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
