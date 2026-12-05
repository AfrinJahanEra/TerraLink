import { Search } from 'lucide-react'
import { useEffect, useMemo, useRef, useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { getNavigationForRole } from '../../constants/navigation'
import { REPORT_CATEGORIES } from '../../constants/reports'
import { useApp } from '../../hooks/useApp'
import { useClickOutside } from '../../hooks/useClickOutside'

const LIMIT_PER_GROUP = 4

/** One box that finds pages, water bodies, tasks and reports. Press / anywhere to open it. */
export function CommandSearch() {
  const { role, scope, can } = useApp()
  const navigate = useNavigate()
  const [open, setOpen] = useState(false)
  const [query, setQuery] = useState('')
  const boxRef = useRef(null)
  const inputRef = useRef(null)
  useClickOutside(boxRef, () => setOpen(false), open)

  useEffect(() => {
    function onKeyDown(event) {
      const typing = ['INPUT', 'TEXTAREA', 'SELECT'].includes(event.target.tagName) || event.target.isContentEditable
      if (event.key === '/' && !typing && !event.metaKey && !event.ctrlKey) {
        event.preventDefault()
        setOpen(true)
        requestAnimationFrame(() => inputRef.current?.focus())
      }
    }
    window.addEventListener('keydown', onKeyDown)
    return () => window.removeEventListener('keydown', onKeyDown)
  }, [])

  const groups = useMemo(() => {
    const term = query.trim().toLowerCase()
    if (!term) return []
    const match = (...parts) => parts.join(' ').toLowerCase().includes(term)
    const pages = getNavigationForRole(role.id).flatMap((group) => group.items).filter((item) => match(item.label)).map((item) => ({ id: item.path, label: item.label, to: item.path }))
    const sites = scope.sites.filter((site) => match(site.name, site.location)).map((site) => ({ id: site.id, label: site.name, hint: site.location, to: `/sites/${site.id}` }))
    const tasks = scope.tasks.filter((task) => match(task.id, task.title, task.site)).map((task) => ({ id: task.id, label: task.title, hint: `${task.id} · ${task.site}`, to: `/tasks?task=${task.id}` }))
    const reports = can('community.view')
      ? scope.communityReports.filter((report) => match(report.id, REPORT_CATEGORIES[report.category]?.label ?? '', report.description)).map((report) => ({ id: report.id, label: `${REPORT_CATEGORIES[report.category]?.label ?? 'Report'}`, hint: `${report.id} · ${report.description.slice(0, 60)}`, to: `/community?report=${report.id}` }))
      : []
    return [['Pages', pages], ['Water bodies', sites], ['Tasks', tasks], ['Reports', reports]]
      .map(([title, list]) => [title, list.slice(0, LIMIT_PER_GROUP)])
      .filter(([, list]) => list.length)
  }, [can, query, role.id, scope])

  function go(to) {
    navigate(to)
    setOpen(false)
    setQuery('')
  }

  function onSubmit(event) {
    event.preventDefault()
    const first = groups[0]?.[1][0]
    if (first) go(first.to)
  }

  return (
    <div ref={boxRef} className="relative">
      <button
        type="button"
        onClick={() => { setOpen(true); requestAnimationFrame(() => inputRef.current?.focus()) }}
        aria-label="Search"
        className="flex h-10 items-center gap-2 border border-slate-300 px-3 text-[14px] text-slate-600 transition hover:border-slate-900 hover:text-slate-900"
      >
        <Search size={15} aria-hidden="true" />
        <span className="hidden sm:inline">Search</span>
        <kbd className="hidden rounded-sm border border-slate-300 px-1.5 font-mono text-[12px] text-slate-500 sm:inline">/</kbd>
      </button>

      {open && (
        <div className="absolute right-0 top-12 z-50 w-[min(420px,calc(100vw-2rem))] animate-fade-in border border-slate-300 bg-white shadow-pop">
          <form onSubmit={onSubmit} role="search">
            <input
              ref={inputRef}
              value={query}
              onChange={(event) => setQuery(event.target.value)}
              placeholder="Find a page, lake, task or report"
              aria-label="Search TerraLink"
              className="h-12 w-full border-b border-slate-200 px-4 text-[15px] outline-none placeholder:text-slate-500"
            />
          </form>
          <div className="max-h-[60vh] overflow-y-auto">
            {query.trim() === '' && <p className="px-4 py-4 text-[13px] text-slate-600">Type a name, an id such as TL-104, or a place.</p>}
            {query.trim() !== '' && groups.length === 0 && <p className="px-4 py-4 text-[13px] text-slate-600">Nothing matches "{query.trim()}".</p>}
            {groups.map(([title, list]) => (
              <section key={title} aria-label={title}>
                <h3 className="px-4 pt-3 text-[12px] font-semibold text-slate-500">{title}</h3>
                <ul>
                  {list.map((item) => (
                    <li key={`${title}-${item.id}`}>
                      <button type="button" onClick={() => go(item.to)} className="block w-full px-4 py-2 text-left hover:bg-brand-100">
                        <span className="block text-[14px] font-semibold text-slate-900">{item.label}</span>
                        {item.hint && <span className="block truncate text-[12.5px] text-slate-600">{item.hint}</span>}
                      </button>
                    </li>
                  ))}
                </ul>
              </section>
            ))}
          </div>
        </div>
      )}
    </div>
  )
}
