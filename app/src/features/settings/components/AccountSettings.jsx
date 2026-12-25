import { apiMode } from '@/shared/services/api'
import { useState } from 'react'
import { Link, useNavigate } from 'react-router-dom'
import { ROLE_ACCESS } from '@/domain/access'
import { homePathFor } from '@/domain/roles'
import { useApp } from '@/store/useApp'

const card = 'rounded-2xl bg-white p-5 shadow-card'

function AccessList({ label, items, tone }) {
  return (
    <div>
      <p className={`text-[11px] font-semibold uppercase tracking-[0.12em] ${tone}`}>{label}</p>
      <ul className="mt-1 divide-y divide-slate-100">
        {items.map((item) => <li key={item} className="py-2 text-[13px] leading-5 text-slate-700">{item}</li>)}
      </ul>
    </div>
  )
}

/** The settings tab of the Report & settings page: who you are, what your role can do, and the sample-data reset. */
export function AccountSettings({ onClose }) {
  const { role, can, resetDemo } = useApp()
  const navigate = useNavigate()
  const [confirming, setConfirming] = useState(false)
  const access = ROLE_ACCESS[role.id]
  const initials = role.user.name.split(' ').map((part) => part[0]).slice(0, 2).join('')

  function reset() {
    resetDemo()
    onClose()
    navigate(homePathFor(role.id))
  }

  return (
    <div className="thin-scroll min-h-0 flex-1 overflow-y-auto p-4 sm:p-8">
      <div className="mx-auto max-w-2xl space-y-4">
        {/* A staff pass: the one dark block on the page. */}
        <section aria-label="Account" className="flex items-center gap-4 rounded-2xl bg-brand-900 p-5 text-white shadow-card">
          <span className="grid size-14 shrink-0 place-items-center rounded-full bg-white/10 text-lg font-semibold ring-1 ring-white/25">{initials}</span>
          <div className="min-w-0">
            <p className="truncate text-base font-semibold">{role.user.name}</p>
            <p className="truncate text-xs text-white/60">{role.user.email}</p>
          </div>
          <span className="ml-auto hidden shrink-0 rounded-full bg-white/10 px-3 py-1 text-xs font-semibold sm:block">{role.label}</span>
        </section>

        {access && (
          <section aria-labelledby="access-title" className={card}>
            <h3 id="access-title" className="text-sm font-semibold text-slate-900">{access.headline}</h3>
            <p className="text-xs text-slate-500 sm:hidden">{role.label}</p>
            <div className="mt-4 grid gap-5 sm:grid-cols-2 sm:gap-8">
              <AccessList label="You can" items={access.can} tone="text-brand-700" />
              <AccessList label="You can't" items={access.cannot} tone="text-slate-400" />
            </div>
          </section>
        )}

        {apiMode && (
          <section aria-labelledby="password-title" className={`${card} flex flex-wrap items-center gap-3`}>
            <div className="mr-auto">
              <h3 id="password-title" className="text-sm font-semibold text-slate-900">Password</h3>
              <p className="mt-0.5 text-xs text-slate-500">Choose a new one. You stay signed in.</p>
            </div>
            <Link to="/set-password" onClick={onClose} className="inline-flex h-9 items-center rounded-lg border border-slate-200 px-3.5 text-xs font-semibold text-slate-700 hover:bg-slate-50">Change password</Link>
          </section>
        )}

        {can('workspace.reset') && !apiMode && (
          <section aria-labelledby="sample-title" className={`${card} flex flex-wrap items-center gap-3`}>
            <div className="mr-auto">
              <h3 id="sample-title" className="text-sm font-semibold text-slate-900">Sample data</h3>
              {confirming && <p className="mt-0.5 text-xs text-slate-500">Removes everything added since, for every user.</p>}
            </div>
            {confirming ? (
              <div className="flex gap-2">
                <button type="button" onClick={() => setConfirming(false)} className="h-9 rounded-lg px-3 text-xs font-semibold text-slate-600 hover:bg-slate-100">Cancel</button>
                <button type="button" onClick={reset} className="h-9 rounded-lg bg-rose-600 px-3.5 text-xs font-semibold text-white hover:bg-rose-700">Reset now</button>
              </div>
            ) : (
              <button type="button" onClick={() => setConfirming(true)} className="h-9 rounded-lg border border-slate-200 px-3.5 text-xs font-semibold text-slate-700 hover:bg-slate-50">Reset</button>
            )}
          </section>
        )}
      </div>
    </div>
  )
}
