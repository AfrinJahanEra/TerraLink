import { useCallback, useEffect, useMemo, useState } from 'react'
import { api, apiMode } from '@/shared/services/api'
import { useApp } from '@/store/useApp'
import defaults from './defaultDocs.json'
import { activityDates, builtInDocs, closedNotice, weeklyActivity } from './docsModel'

/** Asks the server for the public page. Never throws: it answers with the state the page should be in. */
async function fetchPage() {
  try {
    return { status: 'api', data: await api.get('/public/docs') }
  } catch (error) {
    const closed = closedNotice(error)
    if (closed) return { status: 'closed', closed }
    if (error?.code === 'network') return { status: 'built-in', reason: 'offline' }
    return { status: 'error', message: error instanceof Error ? error.message : 'The page could not be loaded.' }
  }
}

/**
 * Loads the public /docs page. With the server it asks GET /public/docs, which answers 403 while the page is switched off
 * or outside its window (then nothing of the page is shown). With no server (the demo on a static host) or when the
 * server cannot be reached, it shows the text that ships with the app, the counts the app can work out itself and the facts
 * saved from the repository (docsSnapshot.json).
 *
 * status: loading | api | built-in | closed | error
 */
export function useDocsPage() {
  const app = useApp()
  const [remote, setRemote] = useState(apiMode ? { status: 'loading' } : { status: 'built-in', reason: 'demo' })

  useEffect(() => {
    if (!apiMode) return undefined
    let live = true
    fetchPage().then((result) => { if (live) setRemote(result) })
    return () => { live = false }
  }, [])

  const reload = useCallback(() => {
    if (!apiMode) return
    setRemote({ status: 'loading' })
    fetchPage().then(setRemote)
  }, [])

  // The counts this browser can work out from the demo workspace it holds (sample records plus anything the visitor added).
  const sites = app.sites?.length
  const reports = app.communityReports?.length
  const reportsVerified = app.communityReports?.filter((report) => report.status === 'verified').length
  const tasks = app.tasks?.length
  const tasksCompleted = app.tasks?.filter((task) => task.status === 'completed').length
  const comparisons = app.comparisons?.length
  const activity = useMemo(
    () => weeklyActivity(activityDates({ reports: app.communityReports, tasks: app.tasks, expenses: app.expenses })),
    [app.communityReports, app.tasks, app.expenses],
  )
  const builtIn = useMemo(() => {
    const counts = Object.fromEntries(
      Object.entries({ sites, reports, reports_verified: reportsVerified, tasks, tasks_completed: tasksCompleted, comparisons }).filter(([, value]) => Number.isFinite(value)),
    )
    return builtInDocs(defaults, counts, new Date(), undefined, activity)
  }, [sites, reports, reportsVerified, tasks, tasksCompleted, comparisons, activity])

  const data = remote.status === 'api' ? remote.data : remote.status === 'built-in' ? builtIn : null
  return { ...remote, data, reload, fallbackTeam: defaults.team }
}
