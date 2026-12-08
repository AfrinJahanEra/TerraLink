import { useEffect, useMemo, useRef, useState } from 'react'
import { observe } from '@/features/compare/services/observation'
import { compareObservations } from '@/features/compare/services/sentinel'
import { useApp } from '@/store/useApp'
import { useSiteReport } from './useSiteReport'

// Same time of year, one year apart, in the dry season when Bangladesh has the fewest clouds.
export const DEFAULT_DATES = { from: '2025-02-15', to: '2026-02-15', windowDays: 15 }
/** How many days either side of each date a scene may come from. */
export const SCENE_WINDOWS = [7, 15, 30, 60]
const STARTING = { state: 'loading', message: 'Starting' }

/**
 * Finds the clearest Sentinel-2 scene near each of two dates for one water body and measures the change in
 * its water area. Both dates run in parallel, and run again when the water body or the dates change.
 */
export function useComparison(site, { from, to, windowDays }) {
  const { comparisons } = useApp()
  const [earlier, setEarlier] = useState(STARTING)
  const [later, setLater] = useState(STARTING)
  const runId = useRef(0)

  useEffect(() => {
    if (!site) return undefined
    const id = ++runId.current
    const run = (date, set) => {
      set(STARTING)
      observe({ site, date, windowDays, onStep: (message) => { if (runId.current === id) set({ state: 'loading', message }) } })
        .then((outcome) => {
          if (runId.current !== id) return
          set(outcome.status === 'done' ? { state: 'done', observation: outcome.observation } : { state: 'none', suggestion: outcome.suggestion })
        })
        .catch((error) => {
          if (runId.current === id) set({ state: 'error', message: error instanceof Error ? error.message : 'Something went wrong while reading the imagery.' })
        })
    }
    run(from, setEarlier)
    run(to, setLater)
    return () => { runId.current += 1 }
    // `site` identity changes when workspace data changes; the run depends only on which site and which dates.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [site?.id, from, to, windowDays])

  const result = useMemo(
    () => (site && earlier.state === 'done' && later.state === 'done' ? compareObservations(earlier.observation, later.observation, site) : null),
    [earlier, later, site],
  )
  const siteReport = useSiteReport({ site, earlier: earlier.observation, later: later.observation, result })
  const saved = Boolean(result) && comparisons.some((item) => item.siteId === site.id && item.earlier.id === earlier.observation.id && item.later.id === later.observation.id)

  return { earlier, later, result, siteReport, saved }
}
