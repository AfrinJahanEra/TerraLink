import { Plus, X } from 'lucide-react'
import { useMemo, useState } from 'react'
import { Link, useSearchParams } from 'react-router-dom'
import { SiteFormModal } from '@/features/sites/components/SiteFormModal'
import { Badge } from '@/shared/components/Badge'
import { capsule } from '@/shared/components/capsule'
import { SITE_TYPES } from '@/features/sites/constants/siteOptions'
import { SITE_STATUS, isTaskClosed } from '@/domain/status'
import { useApp } from '@/store/useApp'
import { buildSiteBudgetRows } from '@/domain/budget'
import { cn } from '@/shared/utils/cn'
import { downloadCsv } from '@/shared/services/csv'
import { formatBdt } from '@/shared/utils/currency'
import { formatDateLabel, todayKey } from '@/domain/schedule'

// Columns on wide screens. Coordinators do not see budgets, so their rows have one column fewer.
const COLUMNS = {
  withBudget: 'lg:grid-cols-[minmax(0,1fr)_12rem_4.5rem_4.5rem_10rem_8.5rem]',
  plain: 'lg:grid-cols-[minmax(0,1fr)_12rem_4.5rem_4.5rem_8.5rem]',
}

// A short list is quicker to scan than to search, so the search box appears only from this many sites.
const SEARCH_FROM = 9

const plural = (count, word) => `${count} ${word}${count === 1 ? '' : 's'}`

/** A dash for an empty cell, read out as "none". */
function Empty() {
  return <span className="text-slate-300"><span aria-hidden="true">—</span><span className="sr-only">none</span></span>
}

function Count({ label, value }) {
  return <span className={cn('hidden text-right text-xs tabular-nums lg:block', value ? 'font-semibold text-slate-900' : 'text-slate-300')}><span className="sr-only">{label}: </span>{value}</span>
}

/** One lake. The whole row opens its page; on phones the number columns become one short line. */
function SiteRow({ site, budget, openTasks, nextVisit, columns, showBudget }) {
  const status = SITE_STATUS[site.status] ?? SITE_STATUS.inconclusive
  const hasBudget = Boolean(budget?.planned || budget?.actual)
  const summary = [
    site.openReports > 0 && plural(site.openReports, 'open report'),
    openTasks > 0 && plural(openTasks, 'open task'),
    budget?.overBudget && 'Over budget',
    nextVisit && `Visit ${formatDateLabel(nextVisit.date)}`,
  ].filter(Boolean).join(' · ')

  return (
    <li>
      <Link to={`/sites/${site.id}`} className={cn('grid grid-cols-[minmax(0,1fr)_auto] items-center gap-x-4 gap-y-1.5 px-5 py-3.5 transition-colors hover:bg-slate-50 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-inset focus-visible:ring-brand-400', columns)}>
        <span className="min-w-0">
          <span className="block truncate text-[13px] font-semibold text-slate-900">{site.name}</span>
          <span className="mt-0.5 block truncate text-xs text-slate-500">{site.location} · {site.area}</span>
        </span>
        <span className="justify-self-end lg:justify-self-start"><Badge tone={status.tone} className="whitespace-nowrap">{status.label}</Badge></span>
        <Count label="Open reports" value={site.openReports} />
        <Count label="Open tasks" value={openTasks} />
        {showBudget && (
          <span className="hidden text-right text-xs tabular-nums lg:block">
            <span className="sr-only">Budget used: </span>
            {hasBudget
              ? <><span className={budget.overBudget ? 'font-semibold text-amber-700' : 'text-slate-900'}>{formatBdt(budget.actual)}</span><span className="text-slate-400"> / {formatBdt(budget.planned)}</span></>
              : <Empty />}
          </span>
        )}
        <span className="hidden pl-4 text-xs lg:block">
          <span className="sr-only">Next visit: </span>
          {nextVisit ? <><span className="text-slate-900">{formatDateLabel(nextVisit.date)}</span><span className="text-slate-400"> · {nextVisit.startTime}</span></> : <Empty />}
        </span>
        {summary && <span className="col-span-2 text-xs text-slate-500 lg:hidden">{summary}</span>}
      </Link>
    </li>
  )
}

/**
 * The Sites tab: every lake the person works with, one row each; a row opens the lake's page.
 * Managers also see budgets, can export the list and add a site. A field coordinator sees only the lakes they have tasks at.
 */
export function SitesRegisterPage() {
  const { can, scope, siteBudgets } = useApp()
  const { sites, tasks, expenses, meetings } = scope
  const [searchParams] = useSearchParams()
  const [search, setSearch] = useState('')
  // Links such as "Sites to review" open the list already filtered.
  const [status, setStatus] = useState(() => (SITE_STATUS[searchParams.get('status')] ? searchParams.get('status') : 'all'))
  const [adding, setAdding] = useState(false)
  const [addedId, setAddedId] = useState('')
  const showBudget = can('budget.view')
  const canAdd = can('sites.add')
  const added = sites.find((site) => site.id === addedId)
  const today = todayKey()

  const rows = useMemo(() => {
    const budgets = new Map(showBudget ? buildSiteBudgetRows(sites, tasks, siteBudgets, expenses).map((row) => [row.id, row]) : [])
    return sites.map((site) => ({
      site,
      budget: budgets.get(site.id),
      openTasks: tasks.filter((task) => task.siteId === site.id && !isTaskClosed(task)).length,
      nextVisit: meetings
        .filter((meeting) => meeting.siteId === site.id && meeting.status === 'scheduled' && meeting.date >= today)
        .sort((a, b) => a.date.localeCompare(b.date) || String(a.startTime).localeCompare(String(b.startTime)))[0],
    }))
  }, [expenses, meetings, showBudget, siteBudgets, sites, tasks, today])

  const filters = [
    { id: 'all', label: 'All', count: sites.length },
    ...Object.entries(SITE_STATUS)
      .map(([id, item]) => ({ id, label: item.label, count: sites.filter((site) => site.status === id).length }))
      .filter((filter) => filter.count > 0 || filter.id === status),
  ]
  // Filters only help when the lakes are in more than one state.
  const showFilters = filters.length > 2 || status !== 'all'
  const showSearch = sites.length >= SEARCH_FROM
  const term = showSearch ? search.trim().toLowerCase() : ''
  const shown = rows.filter(({ site }) => (status === 'all' || site.status === status) && (!term || `${site.name} ${site.location}`.toLowerCase().includes(term)))
  const columns = showBudget ? COLUMNS.withBudget : COLUMNS.plain
  const emptyText = sites.length ? 'No sites match.' : canAdd ? 'No sites yet.' : 'Lakes where you have tasks will show here.'

  function exportList() {
    downloadCsv(`terralink-sites-${today}.csv`, [
      ['Site', 'Location', 'Type', 'Responsible authority', 'Status', 'Mapped area', 'Open reports', 'Boundary source', 'Open tasks', 'Planned (BDT)', 'Actual (BDT)', 'Remaining (BDT)', 'Next scheduled visit'],
      ...shown.map(({ site, budget, openTasks, nextVisit }) => [
        site.name, site.location, SITE_TYPES[site.type]?.label ?? 'Lake', site.authority ?? '', SITE_STATUS[site.status]?.label ?? site.status, site.area, site.openReports, site.boundarySource,
        openTasks, budget?.planned ?? 0, budget?.actual ?? 0, budget?.remaining ?? 0, nextVisit ? `${nextVisit.date} ${nextVisit.startTime}` : '',
      ]),
    ])
  }

  return (
    <div className="animate-fade-in space-y-5 pb-8">
      {(showFilters || showSearch || showBudget || canAdd) && (
        <div className="flex flex-wrap items-center gap-2">
          {showFilters && filters.map(({ id, label, count }) => (
            <button key={id} type="button" aria-pressed={status === id} onClick={() => setStatus(id)} className={capsule(status === id, 'sm')}>
              {label}<span className={cn('tabular-nums', status === id ? 'text-slate-500' : 'text-slate-400')}>{count}</span>
            </button>
          ))}
          <div className="ml-auto flex flex-wrap items-center gap-2">
            {showSearch && <input type="search" value={search} onChange={(event) => setSearch(event.target.value)} placeholder="Search lakes" aria-label="Search sites" className="h-9 w-52 rounded-lg border border-slate-200 bg-white px-3 text-xs text-slate-700 outline-none focus:border-brand-400" />}
            {showBudget && <button type="button" onClick={exportList} className="hidden h-9 items-center rounded-lg px-3 text-xs font-semibold text-slate-600 transition-colors hover:bg-slate-100 hover:text-slate-900 sm:inline-flex">Export CSV</button>}
            {canAdd && <button type="button" onClick={() => setAdding(true)} className="inline-flex h-9 items-center gap-1.5 rounded-lg bg-brand-700 px-3.5 text-xs font-semibold text-white transition-colors hover:bg-brand-800"><Plus size={15} />Add site</button>}
          </div>
        </div>
      )}

      {added && (
        <div role="status" className="flex flex-wrap items-center gap-x-4 gap-y-2 rounded-xl bg-green-50 px-4 py-3 text-xs text-green-900">
          <p className="min-w-0 flex-1"><strong className="font-semibold">{added.name}</strong> was added. Next, measure its water area.</p>
          <div className="flex items-center gap-1">
            {can('measurement.run') && <Link to={`/compare/${added.id}`} className="inline-flex h-8 items-center rounded-lg bg-brand-700 px-3 font-semibold text-white transition-colors hover:bg-brand-800">Run comparison</Link>}
            <button type="button" onClick={() => setAddedId('')} aria-label="Dismiss" className="grid size-8 place-items-center rounded-lg text-green-700 hover:bg-green-100"><X size={15} /></button>
          </div>
        </div>
      )}

      <section aria-label="Sites" className="overflow-hidden rounded-xl border border-slate-200 bg-white shadow-card">
        {shown.length ? (
          <>
            <div aria-hidden="true" className={cn('hidden gap-x-4 border-b border-slate-100 px-5 py-2.5 text-[11px] font-medium text-slate-400 lg:grid', columns)}>
              <span>Lake</span>
              <span>Status</span>
              <span className="text-right">Reports</span>
              <span className="text-right">Tasks</span>
              {showBudget && <span className="text-right">Budget used</span>}
              <span className="pl-4">Next visit</span>
            </div>
            <ul className="divide-y divide-slate-100">
              {shown.map((row) => <SiteRow key={row.site.id} {...row} columns={columns} showBudget={showBudget} />)}
            </ul>
          </>
        ) : (
          <p className="px-5 py-12 text-center text-xs text-slate-500">{emptyText}</p>
        )}
      </section>

      {adding && <SiteFormModal onClose={() => setAdding(false)} onCreated={(id) => { setAdding(false); setStatus('all'); setSearch(''); setAddedId(id) }} />}
    </div>
  )
}
