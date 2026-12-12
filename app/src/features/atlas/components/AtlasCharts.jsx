import { Area, Bar, CartesianGrid, ComposedChart, Line, ReferenceLine, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts'
import { monthLabel } from '@/domain/atlas'

const AXIS = { fontSize: 10, fill: '#64748b' }
const COLORS = { jrc: '#2563eb', dw: '#0d9488', plants: '#65a30d', debris: '#b45309' }

function Box({ children, label }) {
  return (
    <div className="pointer-events-none rounded-lg border border-slate-200 bg-white px-3 py-2 text-[11px] shadow-pop">
      <p className="font-semibold text-slate-900">{label}</p>
      <div className="mt-1 space-y-0.5">{children}</div>
    </div>
  )
}

function Row({ color, name, value, dashed = false }) {
  if (value === null || value === undefined) return null
  return (
    <p className="flex items-center gap-1.5 text-slate-600">
      <span aria-hidden="true" className="inline-block h-0.5 w-3" style={{ background: dashed ? `repeating-linear-gradient(90deg, ${color} 0 3px, transparent 3px 5px)` : color }} />
      {name}: <span className="font-semibold tabular-nums text-slate-900">{value}</span>
    </p>
  )
}

const km2 = (value) => (value === null || value === undefined ? null : `${value >= 100 ? Math.round(value).toLocaleString('en-US') : value.toFixed(1)} km²`)

/** Water in a district (or the Dhaka box) year by year: each satellite record as its own line, never joined. */
export function WaterYearsChart({ rows, year, height = 190 }) {
  return (
    <div className="w-full">
      <div style={{ height }}>
      <ResponsiveContainer width="100%" height="100%">
        <ComposedChart data={rows} margin={{ top: 6, right: 8, bottom: 0, left: -6 }}>
          <CartesianGrid stroke="#f1f5f9" vertical={false} />
          <XAxis dataKey="year" type="number" domain={['dataMin', 'dataMax']} tick={AXIS} tickLine={false} axisLine={false} tickCount={6} allowDecimals={false} />
          <YAxis tick={AXIS} tickLine={false} axisLine={false} width={44} tickFormatter={(value) => (value >= 1000 ? `${(value / 1000).toFixed(1)}k` : Math.round(value))} />
          {year && <ReferenceLine x={year} stroke="#0f172a" strokeDasharray="3 3" />}
          <Line dataKey="jrcWater" name="Landsat, all water" stroke={COLORS.jrc} strokeWidth={2} dot={false} connectNulls={false} isAnimationActive={false} />
          <Line dataKey="jrcPermanent" name="Landsat, permanent" stroke={COLORS.jrc} strokeWidth={1.5} strokeDasharray="4 3" dot={false} isAnimationActive={false} />
          <Line dataKey="dwWater" name="Sentinel-2, all water" stroke={COLORS.dw} strokeWidth={2} dot={false} isAnimationActive={false} />
          <Line dataKey="dwPermanent" name="Sentinel-2, permanent" stroke={COLORS.dw} strokeWidth={1.5} strokeDasharray="4 3" dot={false} isAnimationActive={false} />
          <Tooltip
            cursor={{ stroke: '#cbd5e1' }}
            content={({ active, payload, label }) => active && payload?.length ? (
              <Box label={label}>
                <Row color={COLORS.jrc} name="Landsat, all water" value={km2(payload[0]?.payload.jrcWater)} />
                <Row color={COLORS.jrc} name="Landsat, permanent" value={km2(payload[0]?.payload.jrcPermanent)} dashed />
                <Row color={COLORS.dw} name="Sentinel-2, all water" value={km2(payload[0]?.payload.dwWater)} />
                <Row color={COLORS.dw} name="Sentinel-2, permanent" value={km2(payload[0]?.payload.dwPermanent)} dashed />
              </Box>
            ) : null}
          />
        </ComposedChart>
      </ResponsiveContainer>
      </div>
      <ChartKey items={[[COLORS.jrc, 'Landsat'], [COLORS.dw, 'Sentinel-2'], ['#475569', 'All water'], ['#475569', 'Permanent', true]]} />
    </div>
  )
}

/** A lake month by month: open water with its edge uncertainty, and the share of floating plants and debris. */
export function LakeMonthsChart({ rows, month, height = 220 }) {
  const ticks = rows.filter((row) => row.m.endsWith('-01')).map((row) => row.m)
  return (
    <div className="w-full">
      <div style={{ height }}>
      <ResponsiveContainer width="100%" height="100%">
        <ComposedChart data={rows} margin={{ top: 6, right: 0, bottom: 0, left: -6 }}>
          <CartesianGrid stroke="#f1f5f9" vertical={false} />
          <XAxis dataKey="m" ticks={ticks} tickFormatter={(value) => value.slice(0, 4)} tick={AXIS} tickLine={false} axisLine={false} />
          <YAxis yAxisId="ha" tick={AXIS} tickLine={false} axisLine={false} width={40} domain={[0, 'auto']} />
          <YAxis yAxisId="pct" orientation="right" tick={AXIS} tickLine={false} axisLine={false} width={34} domain={[0, (max) => Math.max(10, Math.ceil(max / 10) * 10)]} tickFormatter={(value) => `${value}%`} />
          {month && <ReferenceLine yAxisId="ha" x={month} stroke="#0f172a" strokeDasharray="3 3" />}
          <Bar yAxisId="pct" dataKey="plants" fill={COLORS.plants} fillOpacity={0.45} isAnimationActive={false} />
          <Bar yAxisId="pct" dataKey="debris" fill={COLORS.debris} fillOpacity={0.7} isAnimationActive={false} />
          <Area yAxisId="ha" dataKey="band" stroke="none" fill={COLORS.jrc} fillOpacity={0.15} connectNulls={false} isAnimationActive={false} />
          <Line yAxisId="ha" dataKey="water" stroke={COLORS.jrc} strokeWidth={1.8} dot={{ r: 1.6 }} connectNulls={false} isAnimationActive={false} />
          <Line yAxisId="ha" dataKey="limited" stroke="none" dot={{ r: 2, fill: '#ffffff', stroke: '#94a3b8', strokeWidth: 1 }} activeDot={false} isAnimationActive={false} />
          <Tooltip
            cursor={{ stroke: '#cbd5e1' }}
            content={({ active, payload, label }) => {
              const row = active && payload?.[0]?.payload
              if (!row) return null
              return (
                <Box label={monthLabel(label)}>
                  {row.limited !== null ? <p className="max-w-52 text-slate-500">Limited quality: {row.limited.toFixed(1)} ha measured, but cloud edges or green water make it unreliable. Not compared.</p> : row.water === null ? <p className="text-slate-500">No clear view of the lake</p> : (
                    <>
                      <Row color={COLORS.jrc} name="Open water" value={`${row.water.toFixed(1)} ± ${(row.band[1] - row.water).toFixed(1)} ha`} />
                      <Row color={COLORS.plants} name="Floating plants" value={row.plants === null ? null : `${row.plants.toFixed(1)}%`} />
                      <Row color={COLORS.debris} name="Possible debris" value={row.debris === null ? null : `${row.debris.toFixed(2)}%`} />
                    </>
                  )}
                </Box>
              )
            }}
          />
        </ComposedChart>
      </ResponsiveContainer>
      </div>
      <ChartKey items={[[COLORS.jrc, 'Open water (ha), months of full quality, with uncertainty'], ['#94a3b8', 'Limited-quality month (dot, not compared)'], [COLORS.plants, 'Floating plants (%)'], [COLORS.debris, 'Possible debris (%)']]} />
    </div>
  )
}

function ChartKey({ items }) {
  return (
    <p className="mt-1 flex flex-wrap gap-x-3 gap-y-0.5 text-[10px] text-slate-500">
      {items.map(([color, label, dashed]) => (
        <span key={label} className="inline-flex items-center gap-1">
          <span aria-hidden="true" className="inline-block h-0.5 w-3" style={{ background: dashed ? `repeating-linear-gradient(90deg, ${color} 0 3px, transparent 3px 5px)` : color }} />
          {label}
        </span>
      ))}
    </p>
  )
}
