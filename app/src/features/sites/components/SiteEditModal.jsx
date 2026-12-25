import { LoaderCircle, X } from 'lucide-react'
import { useState } from 'react'
import { Button } from '@/shared/components/Button'
import { useDialogFocus } from '@/shared/hooks/useDialogFocus'

const input = 'mt-1 h-10 w-full rounded-lg border border-slate-200 bg-white px-3 text-base text-slate-700 outline-none focus:border-brand-400 focus:ring-2 focus:ring-brand-100 sm:text-sm'

/** Corrects the name or place of a lake the manager added. The outline stays as it was drawn; the five reference lakes are fixed. */
export function SiteEditModal({ site, onClose, onSave }) {
  const dialogRef = useDialogFocus(onClose)
  const [name, setName] = useState(site.name)
  const [location, setLocation] = useState(site.location)
  const [saving, setSaving] = useState(false)
  const [error, setError] = useState('')

  async function submit(event) {
    event.preventDefault()
    if (name.trim().length < 2) return setError('Enter the name of the water body.')
    if (location.trim().length < 2) return setError('For example Mirpur, Dhaka.')
    setSaving(true)
    setError('')
    try {
      await onSave({ name: name.trim(), location: location.trim() })
    } catch (failure) {
      setError(failure instanceof Error ? failure.message : 'The change could not be saved.')
      setSaving(false)
    }
  }

  return (
    <div ref={dialogRef} className="fixed inset-0 z-[1100] grid place-items-center overflow-hidden bg-slate-950/55 p-4 backdrop-blur-sm" role="dialog" aria-modal="true" aria-labelledby="site-edit-title">
      <button type="button" className="absolute inset-0 cursor-default" onClick={onClose} aria-label="Close" tabIndex={-1} />
      <form onSubmit={submit} className="relative z-10 w-full max-w-md rounded-xl border border-slate-200 bg-white p-5 shadow-pop">
        <div className="flex items-start justify-between gap-3">
          <div>
            <h2 id="site-edit-title" className="text-base font-semibold text-slate-950">Edit water body</h2>
            <p className="mt-1 text-xs leading-5 text-slate-500">Fix the name or the place. The outline stays as it was drawn.</p>
          </div>
          <button type="button" onClick={onClose} aria-label="Close" className="grid size-8 place-items-center rounded-lg text-slate-500 hover:bg-slate-100"><X size={17} /></button>
        </div>
        <label className="mt-4 block text-[11px] font-semibold text-slate-700">Name
          <input value={name} onChange={(event) => { setName(event.target.value); setError('') }} className={input} />
        </label>
        <label className="mt-3 block text-[11px] font-semibold text-slate-700">Place
          <input value={location} onChange={(event) => { setLocation(event.target.value); setError('') }} placeholder="Mirpur, Dhaka" className={input} />
        </label>
        {error && <p role="alert" className="mt-3 text-xs font-medium text-rose-600">{error}</p>}
        <div className="mt-5 flex justify-end gap-2">
          <Button type="button" variant="secondary" onClick={onClose} className="h-9 min-h-9">Cancel</Button>
          <Button type="submit" disabled={saving} className="h-9 min-h-9">{saving && <LoaderCircle size={15} className="animate-spin" />}{saving ? 'Saving' : 'Save changes'}</Button>
        </div>
      </form>
    </div>
  )
}
