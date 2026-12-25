import { Camera, CircleCheck, LoaderCircle, LocateFixed, ScanSearch, X } from 'lucide-react'
import { useCallback, useEffect, useRef, useState } from 'react'
import { categoryRequiresWaste, PHOTO_RULES, REPORT_CATEGORIES, validateReportForm } from '@/domain/reports'
import { findNearbyOpenReports } from '@/domain/duplicates'
import { useApp } from '@/store/useApp'
import { compressImage, putPhoto } from '@/shared/services/photoStore'
import { apiMode } from '@/shared/services/api'
import { summarizeAnalyses } from '@/features/community/services/wasteDetection'
import { attachWastePdf } from '@/features/community/services/wastePdf'
import { cn } from '@/shared/utils/cn'
import { findSiteForPoint } from '@/shared/utils/geo'
import { todayInDhaka } from '@/shared/utils/dates'
import { Button } from '@/shared/components/Button'
import { LocationPicker } from './LocationPicker'
import { HumanCheck } from '@/shared/components/HumanCheck'
import { useT } from '@/shared/i18n/useT'
import { SameProblemDialog } from './SameProblemDialog'
import { WasteScanModal } from './WasteScanModal'

const inputClass = (error) => cn(
  'mt-1 block w-full rounded-lg border bg-white px-3 text-sm text-slate-800 outline-none transition placeholder:text-slate-400 focus:ring-2',
  error ? 'border-rose-400 focus:border-rose-500 focus:ring-rose-100' : 'border-slate-200 focus:border-brand-400 focus:ring-brand-100',
)

/** Red star after the label of a field that must be filled in. */
function Required() {
  return <span aria-hidden="true" className="ml-0.5 text-rose-600">*</span>
}

// Where each required field lives, in page order, so a failed send can scroll to the first one that is missing.
const FIELD_TARGETS = [['photos', 'evidence-heading'], ['category', 'details-heading'], ['observedAt', 'details-heading'], ['description', 'description-field'], ['location', 'location-heading']]

function Field({ label, required = false, error, children }) {
  return (
    <label className="block">
      <span className="text-xs font-semibold text-slate-700">{label}{required && <Required />}</span>
      {children}
      {error && <span role="alert" className="mt-1.5 block text-[11px] font-medium text-rose-600">{error}</span>}
    </label>
  )
}

/** Public report form. Calls `onSubmitted(report)` once the photos and the record are saved. */
export function ReportForm({ initialSiteId = '', onSubmitted }) {
  const { sites, communityReports, submitReport, joinReport } = useApp()
  const { t } = useT()
  const initialSite = sites.find((site) => site.id === initialSiteId) ?? null
  const [photos, setPhotos] = useState([])
  const [category, setCategory] = useState('')
  const [siteId, setSiteId] = useState(initialSite?.id ?? '')
  // Never auto-drop a pin at a lake's centroid: zoom to the chosen lake and let the reporter tap the actual spot.
  const [location, setLocation] = useState(null)
  const [observedAt, setObservedAt] = useState(todayInDhaka())
  const [description, setDescription] = useState('')
  const [reporterName, setReporterName] = useState('')
  const [contact, setContact] = useState('')
  const [errors, setErrors] = useState({})
  const [submitError, setSubmitError] = useState('')
  const [locating, setLocating] = useState(false)
  const [submitting, setSubmitting] = useState(false)
  const previews = useRef(new Set())
  const fileInput = useRef(null)
  // Photos waiting in, or reopened in, the AI waste detection window.
  const [scanUrls, setScanUrls] = useState([])
  // Open reports close by that may show the same problem, asked about before sending; and the answer being saved.
  const [sameProblem, setSameProblem] = useState(null)
  const [choosing, setChoosing] = useState('')
  const [choiceError, setChoiceError] = useState('')

  useEffect(() => {
    const urls = previews.current
    return () => urls.forEach((url) => URL.revokeObjectURL(url))
  }, [])

  const focusSite = sites.find((site) => site.id === siteId) ?? null
  const scanItems = photos.filter((photo) => scanUrls.includes(photo.url))
  const allScanned = photos.every((photo) => photo.analysis)
  const wasteFound = photos.some((photo) => photo.analysis?.hasWaste)
  const requiresWaste = categoryRequiresWaste(category)

  function addFiles(fileList) {
    const next = []
    let problem = ''
    Array.from(fileList).forEach((file) => {
      if (!PHOTO_RULES.types.includes(file.type)) problem = `${file.name} is not a JPG, PNG or WebP image.`
      else if (file.size > PHOTO_RULES.maxBytes) problem = `${file.name} is larger than 10 MB.`
      else next.push(file)
    })
    const room = PHOTO_RULES.maxFiles - photos.length
    if (next.length > room) problem = `You can attach up to ${PHOTO_RULES.maxFiles} photos.`
    const accepted = next.slice(0, Math.max(room, 0)).map((file) => {
      const url = URL.createObjectURL(file)
      previews.current.add(url)
      return { file, url, analysis: null, annotatedBlob: null, annotatedUrl: '' }
    })
    setPhotos((current) => [...current, ...accepted])
    if (accepted.length) setScanUrls(accepted.map((photo) => photo.url))
    setErrors((current) => ({ ...current, photos: problem }))
    if (fileInput.current) fileInput.current.value = ''
  }

  function removePhoto(url) {
    const removed = photos.find((photo) => photo.url === url)
    ;[url, removed?.annotatedUrl].filter(Boolean).forEach((item) => {
      URL.revokeObjectURL(item)
      previews.current.delete(item)
    })
    setPhotos((current) => current.filter((photo) => photo.url !== url))
    setScanUrls((current) => current.filter((item) => item !== url))
  }

  const handleScanResult = useCallback((url, { analysis, annotatedBlob, serverId, annotatedId }) => {
    const annotatedUrl = annotatedBlob ? URL.createObjectURL(annotatedBlob) : ''
    if (annotatedUrl) previews.current.add(annotatedUrl)
    setPhotos((current) => current.map((photo) => (photo.url === url ? { ...photo, analysis, annotatedBlob, annotatedUrl, serverId, annotatedId } : photo)))
    if (analysis.hasWaste) {
      setCategory((current) => current || 'waste_dumping')
      setErrors((current) => ({ ...current, photos: '', category: '' }))
    }
  }, [])

  function chooseSite(id) {
    setSiteId(id)
    setErrors((current) => ({ ...current, location: '' }))
    // Selecting a lake focuses the map on it without silently placing a pin at the lake's centre.
    if (location && id !== 'other') {
      const matched = findSiteForPoint(location, sites)
      if (matched?.id !== id) setLocation(null)
    }
  }

  function pickLocation(point) {
    setLocation(point)
    setSiteId(findSiteForPoint(point, sites)?.id ?? 'other')
    setErrors((current) => ({ ...current, location: '' }))
  }

  function useMyLocation() {
    if (!navigator.geolocation) {
      setErrors((current) => ({ ...current, location: 'This browser cannot share your location. Tap the map instead.' }))
      return
    }
    setLocating(true)
    navigator.geolocation.getCurrentPosition(
      (position) => { setLocating(false); pickLocation([position.coords.latitude, position.coords.longitude]) },
      () => { setLocating(false); setErrors((current) => ({ ...current, location: 'Your location could not be read. Tap the map instead.' })) },
      { enableHighAccuracy: true, timeout: 10000 },
    )
  }

  function validate() {
    return validateReportForm({ photos, category, observedAt, today: todayInDhaka(), description, location, siteId })
  }

  async function handleSubmit(event) {
    event.preventDefault()
    const found = validate()
    setErrors(found)
    setSubmitError('')
    const first = FIELD_TARGETS.find(([key]) => found[key])
    if (first) {
      document.getElementById(first[1])?.scrollIntoView({ behavior: 'smooth', block: 'center' })
      return
    }

    // Someone may have reported this already: ask before a second report of the same problem is opened.
    const types = [...new Set(photos.flatMap((photo) => photo.analysis?.types ?? []))]
    const matches = findNearbyOpenReports({ latitude: location[0], longitude: location[1], category, types }, communityReports)
    if (matches.length) {
      setChoiceError('')
      setSameProblem(matches)
      return
    }
    setSubmitting(true)
    try {
      await send()
    } catch (error) {
      setSubmitError(failure(error))
      setSubmitting(false)
    }
  }

  const failure = (error) => (error instanceof Error ? error.message : 'The report could not be saved. Please try again.')
  const reporter = () => ({ name: reporterName.trim(), email: '', contact: contact.trim() })

  /**
   * On the server the photos were sent and checked as they were picked: the report only names them. In the local demo they are
   * kept in this browser now, with the check's result.
   */
  async function storePhotos() {
    const stamp = Date.now()
    const stored = []
    const analyses = []
    if (apiMode) photos.forEach((photo) => stored.push({ id: photo.serverId, name: photo.file.name }))
    else {
      for (const [index, photo] of photos.entries()) {
        const id = `photo-${stamp}-${index}`
        await putPhoto(id, await compressImage(photo.file))
        stored.push({ id, name: photo.file.name })
        const annotatedPhotoId = photo.annotatedBlob ? `ai-photo-${stamp}-${index}` : null
        if (annotatedPhotoId) await putPhoto(annotatedPhotoId, photo.annotatedBlob)
        analyses.push({ ...photo.analysis, photoId: id, annotatedPhotoId, name: photo.file.name })
      }
    }
    return { stamp, stored, analyses }
  }

  /** A new report. `possibleDuplicateOf` is the report close by that the resident said is a different problem. */
  async function send(possibleDuplicateOf = null) {
    const { stamp, stored, analyses } = await storePhotos()
    const report = await submitReport({
      siteId: siteId && siteId !== 'other' ? siteId : null,
      category,
      description: description.trim(),
      latitude: location[0],
      longitude: location[1],
      observedAt,
      photos: stored,
      ...(apiMode ? {} : { aiAnalysis: { ...summarizeAnalyses(analyses), pdfId: `ai-report-${stamp}` } }),
      ...(possibleDuplicateOf ? { possibleDuplicateOf } : {}),
      reporter: reporter(),
    })
    // The PDF is rebuilt from the saved analysis when it is opened, so a failure here does not block the report.
    if (!apiMode && report.aiAnalysis?.hasWaste) await attachWastePdf(report, sites.find((site) => site.id === report.siteId)?.name).catch(() => undefined)
    onSubmitted(report)
  }

  /** The same problem: the photos and what the resident wrote go to that report, and they follow it. */
  async function join(target) {
    const { stamp, stored, analyses } = await storePhotos()
    // Locally the photo check is kept on the report, so it is worked out again with the new photos (and a new PDF, built when opened).
    const aiAnalysis = apiMode ? undefined : { ...summarizeAnalyses([...(target.aiAnalysis?.photos ?? []), ...analyses]), pdfId: `ai-report-${stamp}` }
    const report = await joinReport(target.id, { target, latitude: location[0], longitude: location[1], photos: stored, aiAnalysis, description: description.trim(), reporter: reporter() })
    onSubmitted(report)
  }

  async function choose(choice, run) {
    setChoosing(choice)
    setChoiceError('')
    try {
      await run()
    } catch (error) {
      setChoiceError(failure(error))
      setChoosing('')
    }
  }

  const fieldHeight = 'h-10'

  return (
    <form onSubmit={handleSubmit} noValidate className="grid grid-cols-1 gap-3 lg:min-h-[calc(100svh-130px)] lg:flex-1 lg:grid-cols-2 lg:grid-rows-[minmax(0,1fr)_auto]">
      {/* Left: everything the person fills in */}
      <section aria-label="Your report" className="flex flex-col gap-2.5 rounded-xl border border-slate-200 bg-white p-4 shadow-card lg:col-start-1 lg:row-span-2 lg:row-start-1 lg:pb-[4.5rem]">
        <div id="evidence-heading">
          <p className="mb-1 text-xs font-semibold text-slate-700">{t('Photo')}<Required /></p>
          <div className="grid grid-cols-3 gap-2.5">
            {photos.map((photo, index) => (
              <div key={photo.url} className={cn('relative h-24 overflow-hidden rounded-lg border bg-slate-100 lg:h-32', photo.analysis?.hasWaste ? 'border-green-500 ring-2 ring-green-500/30' : 'border-slate-200')}>
                <button type="button" onClick={() => setScanUrls([photo.url])} aria-label={`Open AI result for photo ${index + 1}`} className="block size-full">
                  <img src={photo.annotatedUrl || photo.url} alt={`Selected photo ${index + 1}`} className="size-full object-cover" />
                </button>
                <span className={cn('pointer-events-none absolute bottom-1.5 left-1.5 inline-flex items-center gap-1 rounded-md px-1.5 py-0.5 text-[10px] font-semibold shadow-card', photo.analysis?.hasWaste ? 'bg-green-500 text-white' : 'bg-white/95 text-slate-600')}>
                  {photo.analysis?.hasWaste ? <><CircleCheck size={11} />Waste {Math.round(photo.analysis.confidence * 100)}%</> : photo.analysis ? 'No waste' : <><ScanSearch size={11} />Scanning</>}
                </span>
                <button type="button" onClick={() => removePhoto(photo.url)} aria-label={`Remove photo ${index + 1}`} className="absolute right-1.5 top-1.5 grid size-7 place-items-center rounded-md bg-white/95 text-slate-700 shadow-card hover:text-rose-600"><X size={14} /></button>
              </div>
            ))}
            {photos.length < PHOTO_RULES.maxFiles && (
              <label className={cn('flex h-24 cursor-pointer items-center justify-center gap-3 lg:h-32 rounded-lg border border-dashed bg-slate-50 px-3 text-slate-500 transition hover:border-brand-400 hover:bg-white', errors.photos ? 'border-rose-400 bg-rose-50/40' : 'border-slate-300', photos.length === 0 && 'col-span-3')}>
                <Camera size={20} className="shrink-0" />
                <span className="min-w-0">
                  <span className="block text-xs font-semibold text-slate-700">{t(photos.length === 0 ? 'Add a photo of the problem' : 'Add another')}</span>
                  {photos.length === 0 && <span className="block text-[11px] text-slate-400">Up to {PHOTO_RULES.maxFiles} photos</span>}
                </span>
                <input ref={fileInput} type="file" accept={PHOTO_RULES.types.join(',')} multiple className="sr-only" onChange={(event) => addFiles(event.target.files)} />
              </label>
            )}
          </div>
          {errors.photos
            ? <p role="alert" className="mt-2 text-[11px] font-medium text-rose-600">{errors.photos}</p>
            : photos.length > 0 && (!allScanned
              ? <p className="mt-2 text-[11px] text-slate-500">{t('Checking your photo…')}</p>
              : !wasteFound && (requiresWaste
                ? <p className="mt-2 text-[11px] font-medium text-amber-700">No waste found. Try a closer photo, or choose a non-waste problem type.</p>
                : category
                  ? <p className="mt-2 text-[11px] text-slate-500">No solid waste detected — okay for this problem type; the team will review your photo.</p>
                  : <p className="mt-2 text-[11px] text-slate-500">No solid waste detected. You can still submit water pollution, encroachment, or water-level reports.</p>))}
        </div>

        <div id="details-heading" className="grid grid-cols-1 gap-3 sm:grid-cols-2">
          <Field label={t('Type of problem')} required error={errors.category}>
            <select
              value={category}
              onChange={(event) => {
                const nextCategory = event.target.value
                setCategory(nextCategory)
                setErrors((current) => ({ ...current, category: '', ...(!categoryRequiresWaste(nextCategory) ? { photos: '' } : {}) }))
              }}
              className={cn(inputClass(errors.category), fieldHeight)}
            >
              <option value="">{t('Choose a type')}</option>
              {Object.entries(REPORT_CATEGORIES).map(([id, item]) => <option key={id} value={id}>{t(item.label)}</option>)}
            </select>
          </Field>
          <Field label={t('Date you saw it')} required error={errors.observedAt}>
            <input type="date" value={observedAt} max={todayInDhaka()} onChange={(event) => { setObservedAt(event.target.value); setErrors((current) => ({ ...current, observedAt: '' })) }} className={cn(inputClass(errors.observedAt), fieldHeight)} />
          </Field>
        </div>

        <label id="description-field" className="flex flex-1 flex-col">
          <span className="text-xs font-semibold text-slate-700">{t('What did you see?')}<Required /></span>
          <textarea value={description} onChange={(event) => { setDescription(event.target.value); setErrors((current) => ({ ...current, description: '' })) }} rows={3} maxLength={600} placeholder={t('Plastic bags and household waste piled along the north bank, about 10 metres long.')} className={cn(inputClass(errors.description), 'min-h-20 flex-1 resize-none py-2 text-[13px] leading-5')} />
          {errors.description && <span role="alert" className="mt-1.5 block text-[11px] font-medium text-rose-600">{errors.description}</span>}
        </label>

        <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
          <label className="block">
            <span className="text-xs font-semibold text-slate-700">{t('Your name')}</span>
            <input value={reporterName} onChange={(event) => setReporterName(event.target.value)} maxLength={60} autoComplete="name" placeholder={t('Optional')} className={cn(inputClass(), fieldHeight)} />
          </label>
          <label className="block">
            <span className="text-xs font-semibold text-slate-700">{t('Phone or email')}</span>
            <input value={contact} onChange={(event) => setContact(event.target.value)} maxLength={60} autoComplete="tel" placeholder={t('Optional')} title="Only the team sees this, in case they need to ask you something." className={cn(inputClass(), fieldHeight)} />
          </label>
        </div>
      </section>

      {/* Right: the map */}
      <section id="location-heading" aria-label="Where is it?" className="flex flex-col rounded-xl border border-slate-200 bg-white p-4 shadow-card lg:col-start-2 lg:row-span-2 lg:row-start-1">
        <div className="grid grid-cols-[minmax(0,1fr)_auto] items-end gap-2">
          <Field label={t('Where is it?')} required>
            <select value={siteId} onChange={(event) => chooseSite(event.target.value)} className={cn(inputClass(errors.location), fieldHeight)}>
              <option value="">{t('Choose a lake or pond')}</option>
              {sites.map((site) => <option key={site.id} value={site.id}>{site.name}</option>)}
              <option value="other">{t('Somewhere else')}</option>
            </select>
          </Field>
          <Button type="button" variant="secondary" onClick={useMyLocation} disabled={locating} title="At the spot now? Put the pin where you are, using your phone's location." className="h-10 px-3">
            {locating ? <LoaderCircle size={15} className="animate-spin" /> : <LocateFixed size={15} className="text-slate-600" />}{t("I'm here")}
          </Button>
        </div>
        <LocationPicker sites={sites} value={location} focusSite={focusSite} onChange={pickLocation} className={cn('mt-3 h-72 lg:h-auto lg:min-h-48 lg:flex-1', errors.location && 'ring-2 ring-rose-400')} />
        {errors.location && <p role="alert" className="mt-2 text-[11px] font-medium text-rose-600">{errors.location}</p>}
      </section>

      {/* Send: in the form card's bottom-right corner on wide screens, after the map on phones */}
      <div className="relative z-10 flex flex-col items-stretch gap-2 lg:col-start-1 lg:row-start-2 lg:flex-row lg:items-center lg:justify-end lg:self-end lg:p-4">
        {submitError && <p role="alert" className="text-xs font-medium text-rose-600">{submitError}</p>}
        <HumanCheck />
        <Button type="submit" disabled={submitting} className="h-10 px-6">
          {submitting && <LoaderCircle size={15} className="animate-spin" />}{t(submitting ? 'Sending' : 'Send report')}
        </Button>
      </div>

      {sameProblem && (
        <SameProblemDialog
          matches={sameProblem}
          busy={choosing}
          error={choiceError}
          onJoin={(report) => choose(report.id, () => join(report))}
          onNew={() => choose('new', () => send(sameProblem[0].report.id))}
          onClose={() => setSameProblem(null)}
        />
      )}
      {scanItems.length > 0 && <WasteScanModal items={scanItems} category={category} onResult={handleScanResult} onRemove={removePhoto} onClose={() => setScanUrls([])} />}
    </form>
  )
}
