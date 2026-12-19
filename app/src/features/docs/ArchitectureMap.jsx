import { ArrowDownRight, ArrowUpLeft, ChevronRight } from 'lucide-react'
import { useMemo, useState } from 'react'
import { cn } from '@/shared/utils/cn'
import { endpointList } from './docsModel'
import { connectionsOf } from './parseArchitecture'
import { STATE_STYLE } from './statusStyle'

/** A part's live state, when it is tied to one of the checks the page runs from the reader's browser. */
function stateOf(node, status) {
  if (!node.status || !status?.results?.[node.status]) return null
  return status.results[node.status]
}

function Detail({ map, node, layer, status, live }) {
  const links = connectionsOf(map, node.id)
  const state = stateOf(node, status)
  const endpoints = node.endpoints ? endpointList(live) : null
  const style = state ? STATE_STYLE[state.state] : null
  return (
    <div className="rounded-xl border border-slate-200 bg-slate-50/60 p-5" aria-live="polite">
      <p className="text-[11px] font-semibold uppercase tracking-wider text-slate-400">{layer}</p>
      <div className="mt-1 flex flex-wrap items-center gap-x-3 gap-y-1">
        <h4 className="text-lg font-bold text-slate-900">{node.name}</h4>
        {style && (
          <span className={cn('inline-flex items-center gap-1.5 text-xs font-semibold', style.text)}>
            <span aria-hidden="true" className={cn('size-1.5 rounded-full', style.dot)} />{style.label}{state.ms != null ? ` · ${state.ms} ms` : ''}
          </span>
        )}
      </div>
      <p className="mt-2 text-[15px] leading-7 text-slate-700">{node.detail}</p>
      {endpoints && <p className="mt-2 text-sm text-slate-600"><strong className="font-semibold text-slate-900">{endpoints.total}</strong> endpoints, <strong className="font-semibold text-slate-900">{endpoints.open}</strong> open to anyone. See <a href="#api" className="font-semibold text-brand-700 hover:underline">API documentation</a>.</p>}
      {(links.out.length > 0 || links.in.length > 0) && (
        <div className="mt-4 grid gap-4 sm:grid-cols-2">
          {[['Sends to', links.out, ArrowDownRight], ['Used by', links.in, ArrowUpLeft]].filter(([, list]) => list.length).map(([title, list, Icon]) => (
            <div key={title}>
              <p className="text-xs font-semibold text-slate-500">{title}</p>
              <ul className="mt-1.5 space-y-1.5">
                {list.map((item) => (
                  <li key={`${title}-${item.id}`} className="flex items-start gap-2 text-sm leading-5">
                    <Icon size={15} aria-hidden="true" className="mt-0.5 shrink-0 text-brand-600" />
                    <span><span className="font-semibold text-slate-800">{item.name}</span>{item.label && <span className="text-slate-600">: {item.label}</span>}</span>
                  </li>
                ))}
              </ul>
            </div>
          ))}
        </div>
      )}
      {node.href && <a href={node.href} className="mt-4 inline-flex items-center gap-1 text-sm font-semibold text-brand-700 hover:text-brand-900">Read more<ChevronRight size={15} aria-hidden="true" /></a>}
    </div>
  )
}

/**
 * The ```architecture block drawn as a map: one column a layer, one button a part. Choosing a part lights up the parts it
 * talks to and fades the rest, and the panel below says what it does, what it sends to and what uses it. A part tied to a
 * service check shows its live state. Printed, every part shows and the panel is the one for the first part.
 */
export function ArchitectureMap({ map, status, live }) {
  const first = map.layers.flatMap((layer) => layer.nodes).find((node) => node.endpoints)?.id ?? map.layers[0].nodes[0].id
  const [picked, setPicked] = useState(first)
  const near = useMemo(() => {
    const links = connectionsOf(map, picked)
    return new Set([picked, ...links.out.map((item) => item.id), ...links.in.map((item) => item.id)])
  }, [map, picked])
  const layerOf = map.layers.find((layer) => layer.nodes.some((node) => node.id === picked))
  const node = layerOf?.nodes.find((item) => item.id === picked)

  return (
    <div className="space-y-4">
      <p className="text-xs font-medium text-slate-500 print:hidden">Choose a part to see what it does and what it talks to. A dot is a live check from your browser.</p>
      <div className="grid gap-3 md:grid-flow-col md:auto-cols-fr">
        {map.layers.map((layer, index) => (
          <div key={layer.name} className="relative flex flex-col gap-2 rounded-xl bg-slate-50 p-2.5">
            <p className="px-1 text-[11px] font-semibold uppercase tracking-wider text-slate-500">{layer.name}</p>
            {layer.nodes.map((item) => {
              const lit = near.has(item.id)
              const state = stateOf(item, status)
              return (
                <button
                  key={item.id}
                  type="button"
                  onClick={() => setPicked(item.id)}
                  aria-pressed={item.id === picked}
                  className={cn(
                    'flex items-center justify-between gap-2 rounded-lg border bg-white px-3 py-2.5 text-left text-[13px] font-semibold leading-5 transition',
                    item.id === picked ? 'border-brand-600 text-brand-900 shadow-sm ring-2 ring-brand-100' : lit ? 'border-brand-300 text-slate-800' : 'border-slate-200 text-slate-500 opacity-50 hover:opacity-100',
                    'print:opacity-100',
                  )}
                >
                  <span className="min-w-0">{item.name}</span>
                  {state && <span aria-label={STATE_STYLE[state.state].label} className={cn('size-2 shrink-0 rounded-full', STATE_STYLE[state.state].dot)} />}
                </button>
              )
            })}
            {index < map.layers.length - 1 && <ChevronRight aria-hidden="true" size={16} className="absolute -right-[13px] top-1/2 z-10 hidden -translate-y-1/2 rounded-full bg-white text-slate-400 md:block" />}
          </div>
        ))}
      </div>
      {node && <Detail map={map} node={node} layer={layerOf.name} status={status} live={live} />}
    </div>
  )
}
