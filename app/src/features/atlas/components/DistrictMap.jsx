import { useMemo, useRef, useState } from 'react'

/** Bangladesh is small enough for a plain equirectangular map scaled by the cosine of its middle latitude. */
const SCALE = 100
const K = Math.cos((23.7 * Math.PI) / 180)
const project = ([lon, lat]) => [lon * K * SCALE, -lat * SCALE]
// Names are written on districts at least this large; smaller ones show on hover or when picked.
const LABELLED_KM2 = 1000

function ringsOf(geometry) {
  return geometry.type === 'Polygon' ? [geometry.coordinates] : geometry.coordinates
}

function pathFor(geometry) {
  return ringsOf(geometry)
    .flatMap((polygon) => polygon.map((ring) => `M${ring.map((point) => project(point).map((value) => value.toFixed(1)).join(' ')).join('L')}Z`))
    .join('')
}

/** Projected paths, label points and the view box for the districts. */
function buildShapes(features) {
  let minX = Infinity
  let minY = Infinity
  let maxX = -Infinity
  let maxY = -Infinity
  const list = features.map((feature) => {
    for (const polygon of ringsOf(feature.geometry)) {
      for (const [x, y] of polygon[0].map(project)) {
        minX = Math.min(minX, x)
        maxX = Math.max(maxX, x)
        minY = Math.min(minY, y)
        maxY = Math.max(maxY, y)
      }
    }
    const { id, name, areaKm2, label } = feature.properties
    const [lx, ly] = project(label)
    const size = Math.min(8, Math.max(4.2, Math.sqrt(areaKm2) / 8.5))
    return { id, name, areaKm2, d: pathFor(feature.geometry), lx, ly, size }
  })
  const pad = 6
  return { list, viewBox: `${(minX - pad).toFixed(1)} ${(minY - pad).toFixed(1)} ${(maxX - minX + pad * 2).toFixed(1)} ${(maxY - minY + pad * 2).toFixed(1)}` }
}

/**
 * The 64 districts coloured by `paint(id)` → { fill, text, long, dark }. `text` is written under the name and `long`
 * shows on hover; `dark` turns the label white on deep colours. Clicking a district picks it; hovering shows its figure.
 */
export function DistrictMap({ features, paint, selectedId, onSelect, ariaLabel }) {
  const [hover, setHover] = useState(null)
  const frame = useRef(null)
  const shapes = useMemo(() => buildShapes(features), [features])

  const selected = shapes.list.find((shape) => shape.id === selectedId)
  const hovered = hover && shapes.list.find((shape) => shape.id === hover.id)

  function move(event, id) {
    const box = frame.current?.getBoundingClientRect()
    if (box) setHover({ id, x: event.clientX - box.left, y: event.clientY - box.top, width: box.width })
  }

  return (
    <div ref={frame} className="relative">
      <svg viewBox={shapes.viewBox} role="img" aria-label={ariaLabel} className="h-auto w-full select-none" onMouseLeave={() => setHover(null)}>
        <g>
          {shapes.list.map((shape) => (
            <path
              key={shape.id}
              d={shape.d}
              fill={paint(shape.id).fill}
              stroke="#ffffff"
              strokeWidth="0.6"
              strokeLinejoin="round"
              className="cursor-pointer transition-[fill] duration-300 hover:opacity-85"
              onMouseMove={(event) => move(event, shape.id)}
              onClick={() => onSelect(shape.id)}
            />
          ))}
        </g>
        {selected && <path d={selected.d} fill="none" stroke="#0f172a" strokeWidth="1.6" strokeLinejoin="round" pointerEvents="none" />}
        <g pointerEvents="none" className="max-sm:hidden">
          {shapes.list.filter((shape) => shape.areaKm2 >= LABELLED_KM2 || shape.id === selectedId).map((shape) => {
            const { text, dark } = paint(shape.id)
            const color = dark ? '#ffffff' : '#0f172a'
            return (
              <g key={shape.id} textAnchor="middle" fill={color}>
                <text x={shape.lx} y={shape.ly - shape.size * 0.15} fontSize={shape.size * 0.82} fontWeight="600" opacity="0.85">{shape.name}</text>
                <text x={shape.lx} y={shape.ly + shape.size * 0.95} fontSize={shape.size} fontWeight="800">{text}</text>
              </g>
            )
          })}
        </g>
      </svg>
      {hovered && (
        <div
          className="pointer-events-none absolute z-10 w-max max-w-56 rounded-lg bg-slate-950/90 px-3 py-2 text-xs text-white shadow-pop"
          style={{ left: Math.min(hover.x + 14, hover.width - 180), top: hover.y + 14 }}
        >
          <p className="font-semibold">{hovered.name}</p>
          <p className="mt-0.5 text-white/80">{paint(hovered.id).long ?? paint(hovered.id).text}</p>
          <p className="mt-0.5 text-[10px] text-white/55">{hovered.areaKm2.toLocaleString('en-US')} km² · click for its history</p>
        </div>
      )}
    </div>
  )
}
