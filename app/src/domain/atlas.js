/**
 * The water atlas: what each figure on the map means and how it is coloured. Pure functions over the files the
 * pipeline writes to public/atlas (server/scripts/atlas), so they can be tested in Node.
 *
 * Two satellite records are never mixed in one number: Landsat (JRC, 1985–2021) and Sentinel-2 (Dynamic World,
 * 2016–2025). A view always belongs to one of them; 2016–2021 is in both, which shows how far they agree.
 */

export const ATLAS_SOURCES = {
  jrc: { id: 'jrc', label: 'Landsat', long: 'Landsat · JRC Global Surface Water', resolution: '30 m' },
  dw: { id: 'dw', label: 'Sentinel-2', long: 'Sentinel-2 · Dynamic World', resolution: '10 m' },
}

/**
 * A district with more of the area unseen than this in a year (or month) is shown as "too little clear data". For a
 * year the area is what the record covers (`extent`: Landsat's yearly layer only covers places that have ever held
 * water); where a record gives no extent, it is the whole district.
 */
export const MAX_NO_DATA_SHARE = 0.25
export const MAX_NO_DATA_SHARE_MONTH = 0.5

export const NO_DATA_COLOR = '#e2e8f0'

export const METRICS = {
  water: {
    id: 'water',
    label: 'Water share',
    unit: '%',
    help: 'Share of the district that was water at some time in the year: permanent plus seasonal.',
    helpMonth: 'Share of the district that was water in that month.',
    thresholds: [2, 5, 10, 20],
    // Sentinel-2 sees ponds, narrow channels and flooded fields that 30 m Landsat misses, so its shares run higher.
    thresholdsBySource: { dw: [5, 10, 20, 40] },
    colors: ['#e0f2fe', '#93c5fd', '#3b82f6', '#1d4ed8', '#172554'],
  },
  permanent: {
    id: 'permanent',
    label: 'Permanent water',
    unit: '%',
    help: 'Share of the district that was water in every month it could be seen.',
    thresholds: [1, 2, 5, 10],
    thresholdsBySource: { dw: [2, 4, 8, 16] },
    colors: ['#e0f2fe', '#93c5fd', '#3b82f6', '#1d4ed8', '#172554'],
  },
  change: {
    id: 'change',
    label: 'Change',
    unit: '%',
    help: 'Water area against the first year of the same satellite record, so the method never changes in between.',
    helpMonth: 'Water area against the same month of the first year of the same satellite record.',
    thresholds: [-20, -5, 5, 20],
    colors: ['#c2410c', '#fdba74', '#f1f5f9', '#67e8f9', '#0e7490'],
  },
  lost: {
    id: 'lost',
    label: 'Lost since 1984',
    unit: 'km²',
    help: 'Area that was water in the first year of the Landsat record (1984) and was land by the last (2021), from the JRC transitions map. The same for every year on the slider.',
    thresholds: [2, 5, 10, 20],
    colors: ['#fff7ed', '#fed7aa', '#fb923c', '#ea580c', '#7c2d12'],
    static: true,
  },
}

/** A metric with the colour bands that suit one satellite record. */
export function metricFor(id, source) {
  const metric = METRICS[id]
  return { ...metric, thresholds: metric.thresholdsBySource?.[source] ?? metric.thresholds }
}

export const MONTH_NAMES = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec']

/** "2025-02" -> "Feb 2025". */
export function monthLabel(month) {
  const [year, number] = month.split('-')
  return `${MONTH_NAMES[Number(number) - 1]} ${year}`
}

/** The colour band a value falls in: 0 below the first threshold, thresholds.length at or above the last. */
export function binIndex(value, thresholds) {
  let index = 0
  while (index < thresholds.length && value >= thresholds[index]) index += 1
  return index
}

/** Legend labels for the bins, e.g. ["under 2%", "2–5%", ..., "20% and over"]. */
export function binLabels(metric) {
  const { thresholds: t, unit } = metric
  const fmt = (value) => `${value > 0 && metric.id === 'change' ? '+' : ''}${value}${unit === '%' ? '%' : ''}`
  const suffix = unit === '%' ? '' : ` ${unit}`
  return [
    `under ${fmt(t[0])}${suffix}`,
    ...t.slice(0, -1).map((value, index) => `${fmt(value)} to ${fmt(t[index + 1])}${suffix}`),
    `${fmt(t.at(-1))}${suffix} and over`,
  ]
}

/**
 * A step on the timeline: a year (`month` null) or a month of that year. `index` is the year's position in the
 * source's year list.
 */
export function timelineSteps(years, monthly) {
  if (!monthly) return years.map((year, index) => ({ id: String(year), year, index, month: null, label: String(year) }))
  return years.flatMap((year, index) => MONTH_NAMES.map((name, month) => ({
    id: `${year}-${String(month + 1).padStart(2, '0')}`, year, index, month, label: `${name} ${year}`,
  })))
}

/** Water figures for one district (or the Dhaka box) at one step. Areas in km²; `seen` is false when too much was unseen. */
export function stepFigures(series, monthlySeries, step, areaKm2) {
  if (step.month === null) {
    const permanent = series.permanent[step.index]
    const seasonal = series.seasonal[step.index]
    const noData = series.noData[step.index]
    const covered = series.extent?.[step.index] ?? areaKm2
    return { water: permanent + seasonal, permanent, seasonal, noData, seen: noData <= covered * MAX_NO_DATA_SHARE }
  }
  const water = monthlySeries?.w?.[step.index]?.[step.month]
  const noData = monthlySeries?.n?.[step.index]?.[step.month]
  if (water === undefined || noData === undefined) return { water: null, noData: null, seen: false }
  return { water, permanent: null, seasonal: null, noData, seen: noData <= areaKm2 * MAX_NO_DATA_SHARE_MONTH }
}

/**
 * The value a metric shows for a district at a step, or null when it cannot be told ("too little clear data").
 * `change` compares with the first year (or the same month of the first year) of the same source.
 */
export function metricValue(metricId, { district, country, monthly, source, step }) {
  const data = country.districts[district.id]
  if (metricId === 'lost') return data.change.lost
  const series = data[source]
  const monthlySeries = monthly?.districts?.[district.id]?.[source]
  const now = stepFigures(series, monthlySeries, step, district.areaKm2)
  if (!now.seen) return null
  if (metricId === 'water') return (now.water / district.areaKm2) * 100
  if (metricId === 'permanent') return now.permanent === null ? null : (now.permanent / district.areaKm2) * 100
  const first = stepFigures(series, monthlySeries, { ...step, index: 0 }, district.areaKm2)
  if (!first.seen || !first.water) return null
  return ((now.water - first.water) / first.water) * 100
}

export function colorFor(metric, value) {
  return value === null || value === undefined ? NO_DATA_COLOR : metric.colors[binIndex(value, metric.thresholds)]
}

/** Totals over every district at a step; districts with too little clear data are counted in `unseen`. */
export function nationalFigures(country, monthly, districts, source, step) {
  let water = 0
  let permanent = 0
  let seen = 0
  let unseen = 0
  for (const district of districts) {
    const figures = stepFigures(country.districts[district.id][source], monthly?.districts?.[district.id]?.[source], step, district.areaKm2)
    if (!figures.seen) {
      unseen += 1
      continue
    }
    seen += 1
    water += figures.water
    permanent += figures.permanent ?? 0
  }
  return { water, permanent, seen, unseen }
}

/** How many districts fall in each colour band (the counts under the legend, as on the printed map). */
export function binCounts(metric, values) {
  const counts = metric.colors.map(() => 0)
  let missing = 0
  for (const value of values) {
    if (value === null || value === undefined) missing += 1
    else counts[binIndex(value, metric.thresholds)] += 1
  }
  return { counts, missing }
}

/**
 * Yearly series of one district for the chart: one row per year, each source in its own keys. A year the record could
 * not see (see MAX_NO_DATA_SHARE) is a gap in the line, not a drop to zero.
 */
export function districtChartRows(country, districtId, areaKm2 = Infinity) {
  const data = country.districts[districtId]
  const rows = new Map()
  for (const source of ['jrc', 'dw']) {
    const series = data[source]
    country.years[source].forEach((year, index) => {
      const row = rows.get(year) ?? { year }
      const seen = series.noData[index] <= (series.extent?.[index] ?? areaKm2) * MAX_NO_DATA_SHARE
      row[`${source}Water`] = seen ? series.permanent[index] + series.seasonal[index] : null
      row[`${source}Permanent`] = seen ? series.permanent[index] : null
      rows.set(year, row)
    })
  }
  return [...rows.values()].sort((a, b) => a.year - b.year)
}

/**
 * How much more water Sentinel-2 finds than Landsat in the years both cover: { years: [first, last], low, high }, each
 * a ratio of the country's total water in a year. Years where either record could not see 75% of the country, or is
 * missing, are left out. Null when no year qualifies.
 */
export function recordsOverlap(country, districts) {
  const total = (source, year) => {
    const index = country.years[source].indexOf(year)
    if (index < 0) return null
    let water = 0
    let unseen = 0
    let area = 0
    for (const district of districts) {
      const series = country.districts[district.id][source]
      water += series.permanent[index] + series.seasonal[index]
      unseen += series.noData[index]
      area += series.extent?.[index] ?? district.areaKm2
    }
    return unseen > area * MAX_NO_DATA_SHARE || water === 0 ? null : water
  }
  const ratios = []
  for (const year of country.years.dw) {
    const jrc = total('jrc', year)
    const dw = total('dw', year)
    if (jrc && dw) ratios.push({ year, ratio: dw / jrc })
  }
  if (!ratios.length) return null
  return { years: [ratios[0].year, ratios.at(-1).year], low: Math.min(...ratios.map((r) => r.ratio)), high: Math.max(...ratios.map((r) => r.ratio)) }
}

/** The districts that lost the most water since 1984, largest first. */
export function topLosses(country, districts, count = 8) {
  return districts
    .map((district) => ({ district, lost: country.districts[district.id].change.lost, gained: country.districts[district.id].change.gained }))
    .sort((a, b) => b.lost - a.lost)
    .slice(0, count)
}

/* Lakes ------------------------------------------------------------------ */

/** A lake whose water the satellite can tell from its banks (the pipeline's reliability rule); older files had no flag. */
export const lakeIsReliable = (lake) => Boolean(lake?.measurable) && lake.reliable !== false

/**
 * A lake month against the same month a year earlier, with the app's own rule (compareObservations): a change smaller
 * than the combined edge uncertainty is no measurable change. Only months of full quality, at a reliable lake, count.
 */
export function yearOnYear(lake, index) {
  const now = lake.months[index]
  const before = lake.months[index - 12]
  if (!lakeIsReliable(lake) || now?.status !== 'measured' || before?.status !== 'measured') return null
  if (now.quality !== 'suitable' || before.quality !== 'suitable') return null
  const delta = now.waterHa - before.waterHa
  const uncertainty = Math.hypot(now.uncertaintyHa, before.uncertaintyHa)
  const verdict = Math.abs(delta) <= uncertainty ? 'within_uncertainty' : delta < 0 ? 'decrease' : 'increase'
  return { delta, uncertainty, verdict, before }
}

/**
 * Chart rows for a lake. Only months of full quality make the water line (with its uncertainty band); a month of limited
 * quality is a faint dot (`limited`), because cloud edges or green water can make the lake look almost empty that month.
 */
export function lakeChartRows(lake) {
  return lake.months.map((record) => {
    const measured = record.status === 'measured'
    const full = measured && record.quality === 'suitable'
    const waste = full && record.waste?.debris !== undefined ? record.waste : null
    return {
      m: record.m,
      water: full ? record.waterHa : null,
      band: full ? [record.waterHa - record.uncertaintyHa, record.waterHa + record.uncertaintyHa] : null,
      limited: measured && !full ? record.waterHa : null,
      plants: waste ? waste.floatingVegetation * 100 : null,
      debris: waste ? waste.debris * 100 : null,
    }
  })
}

/** The latest month that was measured (`fullOnly`: of full quality), or -1. */
export function latestMeasured(lake, fullOnly = false) {
  for (let index = lake.months.length - 1; index >= 0; index -= 1) {
    const record = lake.months[index]
    if (record.status === 'measured' && (!fullOnly || record.quality === 'suitable')) return index
  }
  return -1
}

/** Reports sent on or before the end of a month (or a year), newest first. Rejected reports are not shown. */
export function reportsUpTo(reports, step) {
  const end = step.month === null ? `${step.year}-12-31` : `${step.year}-${String(step.month + 1).padStart(2, '0')}-31`
  return reports
    .filter((report) => report.status !== 'rejected' && String(report.observedAt ?? report.createdAt).slice(0, 10) <= end)
    .sort((a, b) => String(b.observedAt ?? b.createdAt).localeCompare(String(a.observedAt ?? a.createdAt)))
}

export function formatKm2(value) {
  if (value === null || value === undefined) return '—'
  return value >= 100 ? `${Math.round(value).toLocaleString('en-US')} km²` : `${value.toFixed(1)} km²`
}

export function formatValue(metric, value) {
  if (value === null || value === undefined) return 'Too little clear data'
  if (metric.unit === 'km²') return formatKm2(value)
  const digits = Math.abs(value) < 10 ? 1 : 0
  return `${metric.id === 'change' && value > 0 ? '+' : ''}${value.toFixed(digits)}%`
}
