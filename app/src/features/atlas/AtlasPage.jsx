import { useSearchParams } from 'react-router-dom'
import { CapsuleTabs } from '@/shared/components/CapsuleTabs'
import { recordsOverlap } from '@/domain/atlas'
import { useAtlasData, usePublicReports } from './useAtlasData'
import { CountryView } from './components/CountryView'
import { DhakaView } from './components/DhakaView'

const VIEWS = [{ id: 'bangladesh', label: 'Bangladesh' }, { id: 'dhaka', label: 'Dhaka' }]

function Notes({ country, districts, lakes }) {
  const overlap = country && districts ? recordsOverlap(country, districts.features.map((feature) => feature.properties)) : null
  const items = [
    ['Two satellite records', `Landsat (JRC Global Surface Water, 30 m) goes back to 1985; Sentinel-2 (Dynamic World, 10 m) covers 2016–2025. They are never mixed in one figure: compare a record with itself, not with the other.${overlap ? ` In ${overlap.years[0]}–${overlap.years[1]}, when both could see the country, Sentinel-2 finds ${overlap.low.toFixed(1)} to ${overlap.high.toFixed(1)} times the water Landsat does, most likely because its 10 m pixels pick up ponds and narrow channels that 30 m pixels miss, and because the two use different rules.` : ''}`],
    ['Missing years', 'The Landsat archive over Bangladesh has gaps, mostly 1985–1987 and 1995–1998, when part of the country was not imaged. Those years are greyed out, not filled in.'],
    ['Permanent and seasonal', 'A place is permanent water if it was water in every month it could be seen that year, and seasonal if only in some. Most of Bangladesh’s water is seasonal: monsoon floodplains, the haors of the north-east, and rice fields that are flooded for planting (Sentinel-2 counts these as water too). It is not all lakes and rivers.'],
    ['Clouds', 'Optical satellites cannot see through cloud, so monsoon months are often unseen. A district with more than a quarter of its area unseen in a year (half in a month) is greyed out rather than guessed.'],
    ['What is not counted', 'Figures cover water inside the official district boundaries. The widest channels of the lower Meghna and the estuary lie outside those lines, so their water is not in any district.'],
    ['Lakes', 'Each pilot lake is measured from the clearest Sentinel-2 scene of every month, with the same method as the app’s satellite comparisons. Floating plants and debris come from the TerraLink satellite waste model; it sees patches of 300 m² and more, not single pieces of litter.'],
  ]
  const credits = [
    country?.sources?.jrc?.credit,
    country?.sources?.dw?.credit,
    'Contains modified Copernicus Sentinel data',
    districts?.source?.credit,
    'Imagery © Esri, Maxar, Earthstar Geographics',
    'Lake outlines © OpenStreetMap contributors',
  ].filter(Boolean)
  return (
    <section aria-label="How to read the atlas" className="rounded-2xl border border-slate-200 bg-white p-4 shadow-card sm:p-5">
      <h3 className="text-sm font-semibold text-slate-900">How to read this</h3>
      <dl className="mt-3 grid gap-x-6 gap-y-3 text-xs sm:grid-cols-2">
        {items.map(([term, text]) => <div key={term}><dt className="font-semibold text-slate-700">{term}</dt><dd className="mt-0.5 leading-5 text-slate-600">{text}</dd></div>)}
      </dl>
      <p className="mt-4 border-t border-slate-100 pt-3 text-[10px] leading-4 text-slate-400">
        {credits.join(' · ')}.{country?.generatedAt ? ` Country figures built ${country.generatedAt.slice(0, 10)}.` : ''}{lakes?.generatedAt ? ` Lakes measured up to ${lakes.months.at(-1)}.` : ''}
      </p>
    </section>
  )
}

/**
 * The water atlas, open to everyone: how much water each district of Bangladesh had, year by year (and month by month),
 * and Dhaka's water and pilot lakes over time. Built from static files in public/atlas (server/scripts/atlas).
 */
export function AtlasPage() {
  const [params, setParams] = useSearchParams()
  const view = params.get('view') === 'dhaka' ? 'dhaka' : 'bangladesh'
  const { loading, districts, country, dhaka, lakes } = useAtlasData()
  const reports = usePublicReports()
  const setView = (id) => setParams((current) => {
    if (id === 'dhaka') current.set('view', 'dhaka')
    else current.delete('view')
    return current
  }, { replace: true })

  return (
    <div className="animate-fade-in mx-auto w-full max-w-[1400px] space-y-4 pb-8">
      <header className="flex flex-wrap items-end justify-between gap-3">
        <div>
          <h2 className="text-xl font-bold tracking-tight text-slate-950 sm:text-2xl">Water atlas</h2>
          <p className="mt-0.5 max-w-2xl text-sm text-slate-500">How much water Bangladesh has had, district by district since 1985, and how Dhaka&apos;s lakes are doing month by month, from satellite records and residents&apos; reports.</p>
        </div>
        <CapsuleTabs tabs={VIEWS} value={view} onChange={setView} label="Area" idPrefix="atlas" />
      </header>

      {loading ? (
        <div className="grid h-96 animate-pulse place-items-center rounded-2xl bg-slate-200/60 text-xs text-slate-500">Loading the atlas</div>
      ) : (
        <div id={`atlas-${view}`} role="tabpanel" aria-labelledby={`atlas-tab-${view}`}>
          {view === 'bangladesh' ? (
            districts && country ? <CountryView districts={districts} country={country} /> : (
              <p className="rounded-2xl border border-dashed border-slate-300 bg-white px-5 py-12 text-center text-sm text-slate-500">The country figures are not built yet. Open Dhaka to see the city and its lakes.</p>
            )
          ) : (
            <DhakaView dhaka={dhaka} lakes={lakes} reports={reports} />
          )}
        </div>
      )}

      {!loading && <Notes country={country} districts={districts} lakes={lakes} />}
    </div>
  )
}
