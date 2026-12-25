import { useEffect, useState } from 'react'
import { api, apiMode } from '@/shared/services/api'
import { loadPublic, publicShape } from '@/store/workspaceSync'
import { useApp } from '@/store/useApp'

export const ATLAS_BASE = `${import.meta.env.BASE_URL}atlas/`
const cache = new Map()

/**
 * Reads one atlas file from public/atlas. A file that is not there yet resolves to null: the SPA host answers a
 * missing path with index.html, so anything that is not JSON counts as missing.
 */
export function loadAtlasFile(name) {
  if (!cache.has(name)) {
    cache.set(name, fetch(`${ATLAS_BASE}${name}`, { cache: 'no-cache' })
      .then(async (response) => {
        if (!response.ok || !(response.headers.get('content-type') ?? '').includes('json')) return null
        return response.json()
      })
      .catch(() => null))
  }
  return cache.get(name)
}

/** The yearly files at once; the monthly ones and each lake's finding shapes are read when they are first needed. */
export function useAtlasData() {
  const [state, setState] = useState({ loading: true, districts: null, country: null, dhaka: null, lakes: null })
  useEffect(() => {
    let live = true
    Promise.all(['districts.geojson', 'country.json', 'dhaka.json', 'lakes.json'].map(loadAtlasFile)).then(([districts, country, dhaka, lakes]) => {
      if (live) setState({ loading: false, districts, country, dhaka, lakes })
    })
    return () => { live = false }
  }, [])
  return state
}

/** A file read only once it is asked for (`name` null: nothing yet). */
export function useLazyAtlasFile(name) {
  const [state, setState] = useState({ name: null, data: null })
  useEffect(() => {
    if (!name) return undefined
    let live = true
    loadAtlasFile(name).then((data) => { if (live) setState({ name, data }) })
    return () => { live = false }
  }, [name])
  return { loading: Boolean(name) && state.name !== name, data: state.name === name ? state.data : null }
}

/**
 * The community reports everybody may see. With the server that is the public list (no names or contacts), the same
 * for a visitor and for staff; without it, the reports kept in this browser.
 */
export function usePublicReports() {
  const { communityReports } = useApp()
  const [fromServer, setFromServer] = useState(null)
  useEffect(() => {
    if (!apiMode) return undefined
    let live = true
    loadPublic(api, [])
      .then((result) => { if (live) setFromServer(publicShape(result.data).communityReports) })
      .catch(() => { if (live) setFromServer([]) })
    return () => { live = false }
  }, [])
  return apiMode ? (fromServer ?? []) : communityReports
}
