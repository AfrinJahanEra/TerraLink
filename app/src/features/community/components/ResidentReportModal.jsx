import { X } from 'lucide-react'
import { useEffect, useState } from 'react'
import { REPORT_CATEGORIES } from '@/domain/reports'
import { Button } from '@/shared/components/Button'
import { serverPhotos } from '@/shared/services/api'
import { todayInDhaka } from '@/shared/utils/dates'

const field = 'mt-1.5 h-10 w-full rounded-lg border border-slate-200 bg-white px-3 text-base text-slate-700 outline-none focus:border-brand-400 sm:text-xs'
const label = 'text-xs font-semibold text-slate-700'
const OTHER = 'other-place'

/**
 * A manager enters a report for a resident who has no smartphone (a phone call, a visit to the office). It goes in like any
 * other report, marked as entered by staff, and is reviewed in the same list. Photos are optional here: ones the resident
 * handed over are checked for waste like any other, and a report without any is sent for a field check before it is verified.
 */
export function ResidentReportModal({ open, sites, onClose, onSave }) {
  const [category, setCategory] = useState('waste_dumping')
  const [siteId, setSiteId] = useState(sites[0]?.id ?? OTHER)
  const [latitude, setLatitude] = useState('')
  const [longitude, setLongitude] = useState('')
  const [observedAt, setObservedAt] = useState(todayInDhaka())
  const [description, setDescription] = useState('')
  const [name, setName] = useState('')
  const [contact, setContact] = useState('')
  const [files, setFiles] = useState([])
  const [error, setError] = useState('')
  const [saving, setSaving] = useState(false)

  useEffect(() => {
    if (!open) return undefined
    const onKeyDown = (event) => { if (event.key === 'Escape') onClose() }
    window.addEventListener('keydown', onKeyDown)
    return () => window.removeEventListener('keydown', onKeyDown)
  }, [onClose, open])

  if (!open) return null

  async function submit(event) {
    event.preventDefault()
    const site = sites.find((item) => item.id === siteId)
    const pin = site ? site.coordinates : [Number(latitude), Number(longitude)]
    if (!site && (!latitude || !longitude || Number.isNaN(pin[0]) || Number.isNaN(pin[1]))) return setError('Enter the latitude and longitude, or choose the water body.')
    if (description.trim().length < 10) return setError('Describe what the resident saw (at least 10 characters).')
    setError('')
    setSaving(true)
    try {
      // Each photo is sent and checked first; the report then names the photos the server kept.
      const photos = []
      for (const file of files) photos.push({ id: (await serverPhotos.scanReportPhoto(file, { staff: true })).id, name: file.name })
      await onSave({ category, description: description.trim(), latitude: pin[0], longitude: pin[1], observedAt, photos, reporter: { name: name.trim(), contact: contact.trim(), email: '' } })
    } catch (failure) {
      setError(failure instanceof Error ? failure.message : 'The report could not be saved.')
      setSaving(false)
    }
  }

  return (
    <div className="fixed inset-0 z-[1000] grid place-items-center bg-slate-950/45 p-4 backdrop-blur-[2px]" role="dialog" aria-modal="true" aria-labelledby="resident-report-title">
      <button type="button" className="absolute inset-0 cursor-default" onClick={onClose} aria-label="Close" />
      <section className="relative z-10 max-h-[calc(100vh-2rem)] w-full max-w-lg overflow-y-auto rounded-xl bg-white shadow-pop">
        <div className="flex items-start justify-between gap-3 px-5 pt-4">
          <div>
            <h2 id="resident-report-title" className="text-sm font-semibold text-slate-900">New report for a resident</h2>
            <p className="mt-0.5 text-xs text-slate-500">For someone who called or came in and has no smartphone. It is marked as entered by staff.</p>
          </div>
          <button type="button" onClick={onClose} aria-label="Close" className="grid size-8 shrink-0 place-items-center rounded-lg text-slate-500 hover:bg-slate-100"><X size={17} /></button>
        </div>

        <form onSubmit={submit} noValidate className="space-y-4 p-5 pt-3">
          <div className="grid gap-4 sm:grid-cols-2">
            <label className="block"><span className={label}>What was seen</span><select value={category} onChange={(event) => setCategory(event.target.value)} className={field}>{Object.entries(REPORT_CATEGORIES).map(([id, item]) => <option key={id} value={id}>{item.label}</option>)}</select></label>
            <label className="block"><span className={label}>Date seen</span><input type="date" value={observedAt} max={todayInDhaka()} onChange={(event) => setObservedAt(event.target.value)} required className={field} /></label>
          </div>
          <label className="block"><span className={label}>Where</span>
            <select value={siteId} onChange={(event) => setSiteId(event.target.value)} className={field}>
              {sites.map((site) => <option key={site.id} value={site.id}>{site.name}</option>)}
              <option value={OTHER}>Somewhere else (enter coordinates)</option>
            </select>
          </label>
          {siteId === OTHER && (
            <div className="grid gap-4 sm:grid-cols-2">
              <label className="block"><span className={label}>Latitude</span><input inputMode="decimal" value={latitude} onChange={(event) => setLatitude(event.target.value)} placeholder="23.7508" className={field} /></label>
              <label className="block"><span className={label}>Longitude</span><input inputMode="decimal" value={longitude} onChange={(event) => setLongitude(event.target.value)} placeholder="90.3927" className={field} /></label>
            </div>
          )}
          <label className="block"><span className={label}>What they saw</span><textarea value={description} onChange={(event) => setDescription(event.target.value)} rows={4} required placeholder="In their own words" className="mt-1.5 w-full rounded-lg border border-slate-200 bg-white px-3 py-2 text-base text-slate-700 outline-none focus:border-brand-400 sm:text-xs" /></label>
          <div className="grid gap-4 sm:grid-cols-2">
            <label className="block"><span className={label}>Resident's name</span><input value={name} onChange={(event) => setName(event.target.value)} autoComplete="off" className={field} /></label>
            <label className="block"><span className={label}>Phone number</span><input value={contact} onChange={(event) => setContact(event.target.value)} inputMode="tel" autoComplete="off" className={field} /></label>
          </div>
          <div>
            <label className="block">
              <span className={label}>Photos they handed over <span className="font-normal text-slate-400">(optional, up to 3)</span></span>
              <input type="file" accept="image/jpeg,image/png,image/webp" multiple onChange={(event) => setFiles(Array.from(event.target.files ?? []).slice(0, 3))} className="mt-1.5 block w-full text-xs text-slate-600 file:mr-3 file:rounded-lg file:border-0 file:bg-slate-100 file:px-3 file:py-2 file:text-xs file:font-semibold file:text-slate-700" />
            </label>
            {files.length > 0 && <p className="mt-1 text-[11px] text-slate-500">{files.length === 1 ? files[0].name : `${files.length} photos`} will be checked for waste when you save.</p>}
          </div>
          {error && <p role="alert" className="text-xs font-medium text-rose-600">{error}</p>}
          <div className="flex justify-end gap-2 pt-1"><Button type="button" variant="secondary" onClick={onClose}>Cancel</Button><Button type="submit" disabled={saving}>{saving ? 'Saving…' : 'Save report'}</Button></div>
        </form>
      </section>
    </div>
  )
}
