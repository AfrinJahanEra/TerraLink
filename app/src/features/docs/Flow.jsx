import { useId } from 'react'
import { FLOW_KINDS, FLOW_SIZE, flowToText, layoutFlow } from './parseFlow'

const BOX = {
  step: { fill: '#ffffff', stroke: '#1e6166', width: 1.5 },
  decision: { fill: '#f1f5f9', stroke: '#94a3b8', width: 1.25 },
  auto: { fill: '#effaf9', stroke: '#7ccfcd', width: 1.25 },
  side: { fill: '#ffffff', stroke: '#94a3b8', width: 1.25, dash: '4 3' },
}
const LINE = '#475569'
const FAINT = '#94a3b8'

function Swatch({ kind }) {
  const style = BOX[kind]
  return <span aria-hidden="true" className="inline-block h-3 w-5 rounded-[3px]" style={{ background: style.fill, border: `1.5px ${style.dash ? 'dashed' : 'solid'} ${style.stroke}` }} />
}

/** A ```flow block: lanes for who does it, numbered steps for when, and arrows between the boxes. */
export function Flow({ flow }) {
  const uid = useId().replace(/[^a-zA-Z0-9_-]/g, '')
  const layout = layoutFlow(flow)
  const { width, height, labelW, headerH } = layout
  const S = FLOW_SIZE
  const kinds = Object.keys(FLOW_KINDS).filter((kind) => flow.nodes.some((node) => node.kind === kind) || (kind === 'side' && flow.edges.some((edge) => edge.dashed)))
  const showKey = kinds.includes('decision') || kinds.includes('side')

  return (
    <figure className="print:break-inside-avoid">
      <figcaption className="sr-only">{flowToText(flow)}</figcaption>
      <div className="overflow-x-auto print:overflow-visible">
        <svg aria-hidden="true" viewBox={`0 0 ${width} ${height}`} className="block h-auto w-full print:min-w-0!" style={{ minWidth: Math.round(width * 0.72), maxWidth: Math.round(width * 1.08) }}>
          <defs>
            <marker id={`${uid}-arrow`} viewBox="0 0 8 8" refX="7.5" refY="4" markerWidth="7" markerHeight="7" orient="auto-start-reverse">
              <path d="M0,0 L8,4 L0,8 z" fill={LINE} />
            </marker>
            <marker id={`${uid}-faint`} viewBox="0 0 8 8" refX="7.5" refY="4" markerWidth="7" markerHeight="7" orient="auto-start-reverse">
              <path d="M0,0 L8,4 L0,8 z" fill={FAINT} />
            </marker>
          </defs>

          {layout.lanes.map((lane, i) => (
            <g key={i}>
              <rect x={0} y={lane.y} width={width} height={lane.h} fill={i % 2 ? '#ffffff' : '#f8fafc'} />
              <line x1={0} x2={width} y1={lane.y} y2={lane.y} stroke="#e2e8f0" />
              {labelW > 0 && (
                <foreignObject x={6} y={lane.y} width={labelW - 14} height={lane.h}>
                  <div className="flex h-full items-center text-[12px] font-semibold leading-4 text-slate-700">{lane.name}</div>
                </foreignObject>
              )}
            </g>
          ))}
          <line x1={0} x2={width} y1={height - 0.5} y2={height - 0.5} stroke="#e2e8f0" />
          {labelW > 0 && <line x1={labelW - 4} x2={labelW - 4} y1={headerH} y2={height} stroke="#e2e8f0" />}

          {flow.columns.length > 0 && layout.columns.map((column) => (
            <text key={column.n} x={column.x} y={headerH / 2 + 4} textAnchor="middle" className="text-[10.5px] font-semibold uppercase tracking-wider">
              <tspan fill="#1e6166">{column.n}</tspan>
              <tspan fill="#64748b" dx="6">{column.name.toUpperCase()}</tspan>
            </text>
          ))}

          {layout.edges.map((edge, i) => (
            <polyline
              key={i}
              points={edge.points.map((p) => `${p.x},${p.y}`).join(' ')}
              fill="none"
              stroke={edge.dashed ? FAINT : LINE}
              strokeWidth={1.3}
              strokeDasharray={edge.dashed ? '4 3' : undefined}
              strokeLinejoin="round"
              markerEnd={`url(#${uid}-${edge.dashed ? 'faint' : 'arrow'})`}
            />
          ))}

          {layout.nodes.map((node) => {
            const style = BOX[node.kind]
            return (
              <g key={node.id}>
                <rect x={node.x - S.boxW / 2} y={node.y - S.boxH / 2} width={S.boxW} height={S.boxH} rx={7} fill={style.fill} stroke={style.stroke} strokeWidth={style.width} strokeDasharray={style.dash} />
                <foreignObject x={node.x - S.boxW / 2 + 4} y={node.y - S.boxH / 2 + 2} width={S.boxW - 8} height={S.boxH - 4}>
                  <div className="flex h-full flex-col items-center justify-center text-center">
                    <p className="text-[11.5px] font-semibold leading-[14px] text-slate-900">{node.label}</p>
                    {node.detail && <p className="mt-0.5 text-[10px] leading-[12px] text-slate-500">{node.detail}</p>}
                  </div>
                </foreignObject>
              </g>
            )
          })}

          {layout.edges.filter((edge) => edge.labelAt).map((edge, i) => (
            <text key={i} x={edge.labelAt.x} y={edge.labelAt.y} textAnchor={edge.labelAt.anchor} dominantBaseline={edge.labelAt.anchor === 'middle' ? 'auto' : 'middle'} fill="#334155" stroke="#ffffff" strokeWidth={3} paintOrder="stroke" className="text-[10.5px] font-semibold">
              {edge.label}
            </text>
          ))}
        </svg>
      </div>
      {showKey && (
        <ul className="mt-3 flex flex-wrap gap-x-5 gap-y-1.5 text-xs text-slate-600">
          {kinds.map((kind) => <li key={kind} className="inline-flex items-center gap-2"><Swatch kind={kind} />{FLOW_KINDS[kind]}</li>)}
        </ul>
      )}
    </figure>
  )
}
