import { X } from 'lucide-react'
import { useEffect, useState } from 'react'
import { FIELD_ROLE } from '@/domain/tasks'
import { Button } from '@/shared/components/Button'

const roles = ['Project Manager', FIELD_ROLE, 'Office Operator', 'GIS Analyst', 'Finance Officer']
const field = 'mt-1.5 h-10 w-full rounded-lg border border-slate-200 bg-white px-3 text-base text-slate-700 outline-none focus:border-brand-400 sm:text-xs'
const label = 'text-xs font-semibold text-slate-700'

export function MemberModal({ open, member, onClose, onSave }) {
  const [name, setName] = useState(member?.name ?? '')
  const [role, setRole] = useState(member?.role ?? FIELD_ROLE)
  const [email, setEmail] = useState(member?.email ?? '')
  const [availability, setAvailability] = useState(member?.availability ?? 'available')
  const [capacity, setCapacity] = useState(String(member?.capacity ?? 4))

  useEffect(() => {
    if (!open) return undefined
    const onKeyDown = (event) => {
      if (event.key === 'Escape') onClose()
    }
    window.addEventListener('keydown', onKeyDown)
    return () => window.removeEventListener('keydown', onKeyDown)
  }, [onClose, open])

  if (!open) return null

  function submit(event) {
    event.preventDefault()
    const initials = name.trim().split(/\s+/).map((part) => part[0]).slice(0, 2).join('').toUpperCase()
    onSave({ name: name.trim(), initials, role, email: email.trim(), availability, capacity: Number(capacity) })
  }

  return (
    <div className="fixed inset-0 z-[1000] grid place-items-center bg-slate-950/45 p-4 backdrop-blur-[2px]" role="dialog" aria-modal="true" aria-labelledby="member-modal-title">
      <button type="button" className="absolute inset-0 cursor-default" onClick={onClose} aria-label="Close" />
      <section className="relative z-10 max-h-[calc(100vh-2rem)] w-full max-w-md overflow-y-auto rounded-xl bg-white shadow-pop">
        <div className="flex items-center justify-between gap-3 px-5 pt-4">
          <h2 id="member-modal-title" className="text-sm font-semibold text-slate-900">{member ? member.name : 'Add member'}</h2>
          <button type="button" onClick={onClose} aria-label="Close" className="grid size-8 place-items-center rounded-lg text-slate-500 hover:bg-slate-100"><X size={17} /></button>
        </div>

        <form onSubmit={submit} className="space-y-4 p-5 pt-3">
          <label className="block"><span className={label}>Name</span><input value={name} onChange={(event) => setName(event.target.value)} required minLength={2} autoFocus={!member} className={field} /></label>
          <label className="block"><span className={label}>Email</span><input type="email" value={email} onChange={(event) => setEmail(event.target.value)} required className={field} /></label>
          <div className="grid gap-4 sm:grid-cols-2">
            <label className="block"><span className={label}>Role</span><select value={role} onChange={(event) => setRole(event.target.value)} className={field}>{roles.map((item) => <option key={item}>{item}</option>)}</select></label>
            <label className="block"><span className={label}>Availability</span><select value={availability} onChange={(event) => setAvailability(event.target.value)} className={field}><option value="available">Available</option><option value="limited">Limited</option><option value="leave">On leave</option></select></label>
          </div>
          {role === FIELD_ROLE && <label className="block"><span className={label}>Max open tasks</span><input type="number" min="1" max="20" value={capacity} onChange={(event) => setCapacity(event.target.value)} required className={field} /></label>}
          <div className="flex justify-end gap-2 pt-1"><Button type="button" variant="secondary" onClick={onClose}>Cancel</Button><Button type="submit">{member ? 'Save' : 'Add'}</Button></div>
        </form>
      </section>
    </div>
  )
}
