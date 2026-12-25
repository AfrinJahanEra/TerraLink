import { Check } from 'lucide-react'
import { useState } from 'react'
import { VERDICT } from '@/domain/observations'
import { useApp } from '@/store/useApp'
import { SCENE_WINDOWS } from '@/features/compare/hooks/useComparison'
import { useNotice } from '@/shared/hooks/useNotice'
import { formatHa, formatPercent, formatSignedHa } from '@/domain/observationFormat'
import { formatShortDate, todayInDhaka } from '@/shared/utils/dates'
import { Button } from '@/shared/components/Button'
import { CapsuleTabs } from '@/shared/components/CapsuleTabs'
import { Toast } from '@/shared/components/Toast'
import { AreaChangeSummary } from './AreaChangeSummary'
import { ComparisonViewer } from './ComparisonViewer'
import { DataQualityPanel } from './DataQualityPanel'
import { GroundEvidencePanel } from './GroundEvidencePanel'
import { HotspotEvidenceCard } from './HotspotEvidenceCard'

const TABS = [{ id: 'summary', label: 'Summary' }, { id: 'area', label: 'Water area' }, { id: 'quality', label: 'Data quality' }]
const inputClass = 'mt-1 block h-10 w-full rounded-lg border border-slate-200 bg-white px-3 text-sm font-normal text-slate-800 outline-none focus:border-brand-400 focus:ring-2 focus:ring-brand-100'

/**
 * A satellite comparison of one water body: the images on the left; the dates, the result with Save, and the
 * details in capsule tabs on the right. `comparison` comes from useComparison. With `fill` it fills a box of fixed
 * height (the floating page) and each side scrolls on its own; without it, it flows with the page.
 */
export function SatelliteComparison({ site, comparison, dates, onDatesChange, fill = false }) {
  const { can, saveComparison } = useApp()
  const { earlier, later, result, siteReport, saved } = comparison
  const [tab, setTab] = useState('summary')
  const [saving, setSaving] = useState(false)
  const [editing, setEditing] = useState(false)
  const [form, setForm] = useState(dates)
  const [formError, setFormError] = useState('')
  const [hotspotId, setHotspotId] = useState('')
  const [notice, showNotice, noticeTone] = useNotice(3500)
  const hotspot = siteReport.wasteReports.find((report) => report.id === hotspotId) ?? null
  const loading = earlier.state === 'loading' || later.state === 'loading'
  const verdict = result ? VERDICT[result.verdict] : null
  const unreliable = result?.verdict === 'not_reliable'

  function toggleDates() {
    setForm(dates)
    setFormError('')
    setEditing((value) => !value)
  }

  function submit(event) {
    event.preventDefault()
    if (!form.from || !form.to) return setFormError('Choose both dates.')
    if (form.from >= form.to) return setFormError('The earlier date must come before the later date.')
    if (form.to > todayInDhaka()) return setFormError('The later date cannot be in the future.')
    if (form.from < '2017-01-01') return setFormError('Sentinel-2 imagery starts in 2017.')
    setFormError('')
    setEditing(false)
    onDatesChange(form)
  }

  function applySuggestion(side, date) {
    const next = { ...dates, [side]: date }
    setForm(next)
    onDatesChange(next)
  }

  async function save() {
    setSaving(true)
    try {
      await saveComparison({ siteId: site.id, earlier: earlier.observation, later: later.observation, result })
      showNotice('Measurement saved to the site record.')
    } catch (error) {
      showNotice(error instanceof Error ? error.message : 'The measurement could not be saved.', 'error')
    } finally {
      setSaving(false)
    }
  }

  const waiting = <p className="py-8 text-center text-xs text-slate-500">{loading ? 'Loading satellite images…' : 'There is no result for these dates.'}</p>
  const panels = {
    summary: () => <GroundEvidencePanel site={site} earlier={earlier.observation} report={siteReport} />,
    area: () => <AreaChangeSummary earlier={earlier.observation} later={later.observation} result={result} />,
    quality: () => <DataQualityPanel site={site} earlier={earlier.observation} later={later.observation} result={result} />,
  }

  return (
    <>
      <div className={fill ? 'min-h-0 flex-1 overflow-y-auto lg:grid lg:grid-cols-[minmax(0,1fr)_380px] lg:grid-rows-[minmax(0,1fr)] lg:overflow-hidden' : 'grid items-start gap-5 lg:grid-cols-[minmax(0,1fr)_380px]'}>
        <div className={fill ? 'p-3 sm:p-5 lg:overflow-y-auto' : 'lg:sticky lg:top-20'}>
          <ComparisonViewer site={site} earlier={earlier} later={later} onUseSuggestion={applySuggestion} wasteReports={siteReport.wasteReports} onSelectHotspot={setHotspotId} maxHeight={fill ? 'calc(100svh - 14rem)' : 'calc(100svh - 20rem)'} />
        </div>

        <aside aria-label="Result and details" className={fill ? 'border-t border-slate-200 bg-white lg:overflow-y-auto lg:border-l lg:border-t-0' : 'overflow-hidden rounded-xl border border-slate-200 bg-white shadow-card'}>
          <section aria-label="Dates" className="border-b border-slate-100 p-5">
            <div className="flex items-center justify-between gap-3">
              <div className="min-w-0">
                <p className="text-xs text-slate-500">Dates</p>
                <p className="mt-0.5 text-sm font-semibold text-slate-900">{formatShortDate(dates.from)} → {formatShortDate(dates.to)}</p>
              </div>
              <button type="button" onClick={toggleDates} aria-expanded={editing} className="h-8 shrink-0 rounded-full px-3 text-xs font-semibold text-slate-600 transition hover:bg-slate-900/[0.05] hover:text-slate-950">{editing ? 'Cancel' : 'Change'}</button>
            </div>
            {editing && (
              <form onSubmit={submit} aria-label="Choose dates" className="mt-4 space-y-3">
                <div className="grid grid-cols-2 gap-3">
                  <label className="block text-xs font-semibold text-slate-700">Earlier<input type="date" value={form.from} min="2017-01-01" max={todayInDhaka()} onChange={(event) => setForm({ ...form, from: event.target.value })} className={inputClass} /></label>
                  <label className="block text-xs font-semibold text-slate-700">Later<input type="date" value={form.to} min="2017-01-01" max={todayInDhaka()} onChange={(event) => setForm({ ...form, to: event.target.value })} className={inputClass} /></label>
                </div>
                <label className="block text-xs font-semibold text-slate-700">Image taken within<select value={form.windowDays} onChange={(event) => setForm({ ...form, windowDays: Number(event.target.value) })} className={inputClass}>{SCENE_WINDOWS.map((days) => <option key={days} value={days}>± {days} days of each date</option>)}</select></label>
                {formError && <p role="alert" className="text-xs font-medium text-rose-600">{formError}</p>}
                <p className="text-[11px] leading-4 text-slate-500">Use the same time of year: the water level follows the monsoon.</p>
                <Button type="submit" className="h-10 w-full">Compare</Button>
              </form>
            )}
          </section>

          <section aria-label="Result" className="border-b border-slate-100 p-5">
            <div aria-live="polite">
              <p className="text-xs text-slate-500">Result</p>
              {result ? (
                <>
                  <p className="mt-0.5 text-lg font-semibold tracking-tight text-slate-950">{verdict.label}{!unreliable && !result.reliable ? ', indicative' : ''}</p>
                  <p className="mt-0.5 text-sm text-slate-600">{unreliable ? verdict.detail : `Water ${formatHa(earlier.observation.waterAreaM2)} → ${formatHa(later.observation.waterAreaM2)}, ${formatSignedHa(result.deltaM2)} (${formatPercent(result.percent)})`}</p>
                </>
              ) : (
                <p className="mt-0.5 text-sm text-slate-500">{loading ? 'Loading satellite images…' : 'No result for these dates. Try other dates.'}</p>
              )}
            </div>
            {result && can('measurement.save') && (
              <Button type="button" onClick={save} disabled={saved || saving} className="mt-4 h-10 w-full">{saved ? <><Check size={15} />Saved to site record</> : saving ? 'Saving… the server is measuring the images' : 'Save to site record'}</Button>
            )}
            {siteReport.pdf.error && <p role="alert" className="mt-2 text-xs font-medium text-rose-600">{siteReport.pdf.error}</p>}
          </section>

          <section aria-label="Details" className="p-5">
            <CapsuleTabs tabs={TABS} value={tab} onChange={setTab} label="Details" idPrefix="comparison" size="sm" />
            {TABS.map(({ id }) => (
              <div key={id} role="tabpanel" id={`comparison-${id}`} aria-labelledby={`comparison-tab-${id}`} hidden={tab !== id} className="mt-4">
                {result ? panels[id]() : waiting}
              </div>
            ))}
          </section>
        </aside>
      </div>

      {hotspot && later.observation && (
        <HotspotEvidenceCard site={site} report={hotspot} later={later.observation} pdf={siteReport.pdf} onDownloadPdf={siteReport.downloadPdf} onClose={() => setHotspotId('')} />
      )}
      <Toast message={notice} tone={noticeTone} />
    </>
  )
}
