import { X } from 'lucide-react'
import { useEffect, useState } from 'react'
import { Button } from '@/shared/components/Button'

export function BudgetAllocationModal({ open, site, planned, onClose, onSave }) {
  const [amount, setAmount] = useState(String(planned ?? 0))

  useEffect(() => {
    if (!open) return undefined
    const onKeyDown = (event) => {
      if (event.key === 'Escape') onClose()
    }
    window.addEventListener('keydown', onKeyDown)
    return () => window.removeEventListener('keydown', onKeyDown)
  }, [onClose, open])

  if (!open || !site) return null

  return (
    <div className="fixed inset-0 z-[1000] grid place-items-center bg-slate-950/45 p-4 backdrop-blur-[2px]" role="dialog" aria-modal="true" aria-labelledby="allocation-modal-title">
      <button type="button" className="absolute inset-0 cursor-default" onClick={onClose} aria-label="Close" />
      <section className="relative z-10 w-full max-w-sm rounded-xl bg-white shadow-pop">
        <div className="flex items-center justify-between gap-3 px-5 pt-4">
          <h2 id="allocation-modal-title" className="text-sm font-semibold text-slate-900">{site.name}</h2>
          <button type="button" onClick={onClose} aria-label="Close" className="grid size-8 place-items-center rounded-lg text-slate-500 hover:bg-slate-100"><X size={17} /></button>
        </div>
        <form onSubmit={(event) => { event.preventDefault(); onSave(Number(amount)) }} className="space-y-4 p-5 pt-3">
          <label className="block">
            <span className="text-xs font-semibold text-slate-700">Budget (৳)</span>
            <input type="number" min="0" step="100" value={amount} onChange={(event) => setAmount(event.target.value)} required autoFocus className="mt-1.5 h-10 w-full rounded-lg border border-slate-200 px-3 text-base tabular-nums text-slate-700 outline-none focus:border-brand-400 sm:text-sm" />
          </label>
          <div className="flex justify-end gap-2"><Button type="button" variant="secondary" onClick={onClose}>Cancel</Button><Button type="submit">Save</Button></div>
        </form>
      </section>
    </div>
  )
}
