import 'leaflet/dist/leaflet.css'
import { latLngBounds } from 'leaflet'
import { LocateFixed, Navigation } from 'lucide-react'
import { useCallback, useEffect, useMemo, useState } from 'react'
import { Circle, CircleMarker, MapContainer, Polygon, TileLayer, Tooltip, ZoomControl, useMap } from 'react-leaflet'
import { isTaskClosed } from '@/domain/status'
import { useApp } from '@/store/useApp'
import { cn } from '@/shared/utils/cn'
import { directionsUrl, distanceKm, formatDistance } from '@/shared/utils/directions'

const DHAKA = [23.775, 90.395]
const OSM_ATTRIBUTION = '&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a> contributors'
const LAKE = { color: '#1e6166', weight: 2, fillColor: '#2a9698', fillOpacity: 0.25 }
const LOCATION_OPTIONS = { enableHighAccuracy: true, timeout: 10000, maximumAge: 60000 }
const canLocate = typeof navigator !== 'undefined' && 'geolocation' in navigator
const WIDE = '(min-width: 1024px)' // lg, where the list floats over the map

/** Moves the map: to every lake and the person at first, to one lake when it is picked, to the person on Locate. */
function Viewport({ lakes, me, view }) {
  const map = useMap()
  useEffect(() => {
    // On wide screens the list covers the map's left side, so keep what matters to the right of it.
    const padding = { paddingTopLeft: [window.matchMedia(WIDE).matches ? 360 : 40, 40], paddingBottomRight: [40, 40] }
    const lake = view.kind === 'lake' && lakes.find((item) => item.id === view.id)
    if (lake) {
      map.flyToBounds(latLngBounds(lake.boundary), { ...padding, maxZoom: 16, duration: 0.5 })
    } else if (view.kind === 'me' && me) {
      map.flyTo(me.position, 15, { duration: 0.5 })
    } else {
      const points = [...lakes.flatMap((item) => item.boundary), ...(me ? [me.position] : [])]
      if (points.length) map.fitBounds(latLngBounds(points), { ...padding, maxZoom: 14 })
    }
  }, [lakes, map, me, view])
  return null
}

/**
 * The field coordinator's map: where they are and the lakes where they have open work, each with how far it is and
 * Directions, which opens Google Maps with the route from where they stand. Nothing else.
 */
export function FieldMapPage() {
  const { scope } = useApp()
  const [me, setMe] = useState(null)
  const [locating, setLocating] = useState(canLocate)
  // A new object each time, so picking the same lake again flies back to it.
  const [view, setView] = useState({ kind: 'all' })

  const lakes = useMemo(() => {
    const open = new Set(scope.tasks.filter((task) => !isTaskClosed(task)).map((task) => task.siteId))
    return scope.sites.filter((site) => open.has(site.id) && site.coordinates && site.boundary?.length)
  }, [scope])
  const distance = (lake) => (me ? distanceKm(me.position, lake.coordinates) : null)
  const sorted = me ? [...lakes].sort((a, b) => distance(a) - distance(b)) : lakes

  const locate = useCallback((focus) => {
    navigator.geolocation.getCurrentPosition(
      (position) => {
        setMe({ position: [position.coords.latitude, position.coords.longitude], accuracy: position.coords.accuracy })
        setLocating(false)
        if (focus) setView({ kind: 'me' })
      },
      () => setLocating(false),
      LOCATION_OPTIONS,
    )
  }, [])

  useEffect(() => {
    if (canLocate) locate(false)
  }, [locate])

  function locateAgain() {
    setLocating(true)
    locate(true)
  }

  const pick = (id) => setView({ kind: 'lake', id })
  const picked = view.kind === 'lake' ? view.id : null
  const status = me ? null : locating ? 'Finding you…' : 'Location off'

  return (
    // Isolated, so the map's own layers stay under the top bar and its menus.
    <div className="relative isolate animate-fade-in space-y-3 lg:space-y-0">
      <div className="relative isolate h-[55svh] overflow-hidden rounded-2xl border border-slate-200 bg-slate-100 shadow-card lg:h-[calc(100svh-7.5rem)]">
        <MapContainer center={DHAKA} zoom={12} zoomControl={false} className="size-full">
          <TileLayer attribution={OSM_ATTRIBUTION} url="https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png" />
          <ZoomControl position="bottomright" />
          <Viewport lakes={lakes} me={me} view={view} />
          {lakes.map((lake) => (
            <Polygon key={lake.id} positions={lake.boundary} pathOptions={{ ...LAKE, weight: lake.id === picked ? 4 : LAKE.weight }} eventHandlers={{ click: () => pick(lake.id) }}>
              <Tooltip permanent direction="center" className="!rounded-md !border-0 !bg-white !px-2 !py-1 !text-[11px] !font-semibold !text-slate-800 !shadow-card">{lake.name}</Tooltip>
            </Polygon>
          ))}
          {me && (
            <>
              <Circle center={me.position} radius={me.accuracy} pathOptions={{ stroke: false, fillColor: '#2563eb', fillOpacity: 0.12 }} />
              <CircleMarker center={me.position} radius={7} pathOptions={{ color: '#ffffff', weight: 3, fillColor: '#2563eb', fillOpacity: 1 }}>
                <Tooltip direction="top" offset={[0, -8]}>You</Tooltip>
              </CircleMarker>
            </>
          )}
        </MapContainer>
        {canLocate && (
          <button type="button" onClick={locateAgain} aria-label="Show my location" className="absolute right-3 top-3 z-[500] grid size-10 place-items-center rounded-xl bg-white text-slate-700 shadow-pop transition hover:text-slate-950">
            <LocateFixed size={18} className={cn(locating && 'animate-pulse')} />
          </button>
        )}
      </div>

      <section aria-labelledby="lakes-title" className="overflow-hidden rounded-2xl border border-slate-200 bg-white shadow-card lg:absolute lg:left-4 lg:top-4 lg:z-[500] lg:max-h-[calc(100%-2rem)] lg:w-80 lg:overflow-y-auto">
        <div className="flex items-center justify-between gap-3 border-b border-slate-100 px-4 py-3">
          <h2 id="lakes-title" className="text-sm font-semibold text-slate-900">Your lakes</h2>
          {status && <span className="text-xs text-slate-500">{status}</span>}
        </div>
        {sorted.length ? (
          <ul className="divide-y divide-slate-100">
            {sorted.map((lake) => (
              <li key={lake.id} className={cn('flex items-center gap-3 px-4 py-3', lake.id === picked && 'bg-slate-50')}>
                <button type="button" onClick={() => pick(lake.id)} className="min-w-0 flex-1 text-left">
                  <span className="block truncate text-sm font-semibold text-slate-900">{lake.name}</span>
                  {me && <span className="block text-xs text-slate-500">{formatDistance(distance(lake))} away</span>}
                </button>
                <a href={directionsUrl(lake.coordinates, me?.position)} target="_blank" rel="noreferrer" className="inline-flex h-9 shrink-0 items-center gap-1.5 rounded-lg bg-brand-700 px-3 text-xs font-semibold text-white transition-colors hover:bg-brand-800">
                  <Navigation size={14} />Directions
                </a>
              </li>
            ))}
          </ul>
        ) : (
          <p className="px-4 py-8 text-center text-xs text-slate-500">No lakes to visit right now.</p>
        )}
      </section>
    </div>
  )
}
