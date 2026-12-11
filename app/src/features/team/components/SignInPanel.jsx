import { useState } from 'react'
import { FIELD_ROLE } from '@/domain/tasks'
import { Button } from '@/shared/components/Button'
import { APP_ROLES, defaultAppRole } from './appRoles'

const field = 'mt-1.5 h-10 w-full rounded-lg border border-slate-200 bg-white px-3 text-base text-slate-700 outline-none focus:border-brand-400 sm:text-xs'
const label = 'text-xs font-semibold text-slate-700'

/** How a person can reach TerraLink: an invite link they open to choose a password, or a temporary password the admin passes on. */
export function DeliveryFields({ delivery, onDelivery, password, onPassword }) {
  return (
    <>
      <fieldset>
        <legend className={label}>How do they get in?</legend>
        <div className="mt-1.5 grid grid-cols-2 gap-1 rounded-lg bg-slate-100 p-1">
          {[['invite', 'Invite link by email'], ['password', 'Temporary password']].map(([id, text]) => (
            <button key={id} type="button" aria-pressed={delivery === id} onClick={() => onDelivery(id)} className={`h-8 rounded-md text-xs font-semibold transition ${delivery === id ? 'bg-white text-slate-900 shadow-sm' : 'text-slate-500 hover:text-slate-800'}`}>{text}</button>
          ))}
        </div>
      </fieldset>
      {delivery === 'password' && (
        <label className="block"><span className={label}>Temporary password</span>
          <input type="text" value={password} onChange={(event) => onPassword(event.target.value)} minLength={8} maxLength={72} autoComplete="off" required placeholder="At least 8 characters" className={field} />
          <span className="mt-1 block text-[11px] text-slate-500">Tell them in person, and ask them to change it.</span>
        </label>
      )}
    </>
  )
}

/** What a refused change says, with the open tasks that block a deactivation listed so the manager knows what to reassign. */
export function AccountProblem({ error }) {
  if (!error) return null
  const tasks = error.details?.open_tasks ?? []
  return (
    <div role="alert" className="rounded-lg bg-rose-50 px-3 py-2.5 text-xs text-rose-700">
      <p className="font-medium">{error.message}</p>
      {tasks.length > 0 && <ul className="mt-1.5 list-disc space-y-0.5 pl-4">{tasks.map((task) => <li key={task.id}>{task.id} · {task.title}</li>)}</ul>}
    </div>
  )
}

function statusText(member) {
  if (member.deactivated) return 'Deactivated. They cannot sign in and are not offered for new work.'
  if (!member.hasLogin) return 'No sign-in yet.'
  if (!member.appRole) return 'Has a login but no role, so they cannot sign in.'
  return member.canSignIn ? `Can sign in as ${member.appRole}.` : `Sign-in is off (role: ${member.appRole}).`
}

/** The admin's controls for one existing person. Each button is its own request, so a refusal only affects that action. */
export function SignInPanel({ member, accounts, onDone }) {
  const [appRole, setAppRole] = useState(member.appRole ?? defaultAppRole(member.role))
  const [canSignIn, setCanSignIn] = useState(Boolean(member.canSignIn))
  const [delivery, setDelivery] = useState('invite')
  const [password, setPassword] = useState('')
  const [managerId, setManagerId] = useState(member.managerId ?? '')
  const [error, setError] = useState(null)
  const [busy, setBusy] = useState(false)

  async function run(action, done) {
    setError(null)
    setBusy(true)
    try {
      await action()
      onDone(done)
    } catch (failure) {
      setError(failure)
    } finally {
      setBusy(false)
    }
  }

  const accessChanged = appRole !== (member.appRole ?? '') || canSignIn !== Boolean(member.canSignIn)
  // Only a field coordinator reports to a manager; someone without an account yet counts by their job title.
  const isCoordinator = member.appRole === 'coordinator' || (!member.appRole && member.role === FIELD_ROLE)

  return (
    <section aria-label="Sign-in" className="space-y-3 border-t border-slate-100 p-5 pt-4">
      <div>
        <h3 className="text-sm font-semibold text-slate-900">Sign-in</h3>
        <p className="mt-0.5 text-xs text-slate-500">{statusText(member)}</p>
      </div>

      {!member.deactivated && !member.hasLogin && (
        <div className="space-y-3">
          <label className="block"><span className={label}>Role</span><select value={appRole} onChange={(event) => setAppRole(event.target.value)} className={field}>{APP_ROLES.map((item) => <option key={item.id} value={item.id}>{item.label}</option>)}</select></label>
          <DeliveryFields delivery={delivery} onDelivery={setDelivery} password={password} onPassword={setPassword} />
          <Button type="button" disabled={busy || (delivery === 'password' && password.length < 8)} onClick={() => run(() => accounts.create({ email: member.email, name: member.name, role: appRole, jobTitle: member.role, delivery, password }), `Sign-in created for ${member.name}.`)}>Create sign-in</Button>
        </div>
      )}

      {!member.deactivated && member.hasLogin && (
        <>
          <div className="grid gap-3 sm:grid-cols-[1fr_auto] sm:items-end">
            <label className="block"><span className={label}>Role</span><select value={appRole} onChange={(event) => setAppRole(event.target.value)} className={field}>{APP_ROLES.map((item) => <option key={item.id} value={item.id}>{item.label}</option>)}</select></label>
            <label className="flex h-10 items-center gap-2 text-xs font-semibold text-slate-700"><input type="checkbox" checked={canSignIn} onChange={(event) => setCanSignIn(event.target.checked)} className="size-4 rounded border-slate-300" />Can sign in</label>
          </div>
          <Button type="button" variant="secondary" disabled={busy || !accessChanged} onClick={() => run(() => accounts.change(member.id, { ...(appRole !== member.appRole ? { role: appRole } : {}), ...(canSignIn !== Boolean(member.canSignIn) ? { canSignIn } : {}) }), 'Sign-in updated.')}>Save sign-in</Button>

          <div className="flex flex-wrap items-end gap-2 border-t border-slate-100 pt-3">
            <label className="min-w-0 flex-1"><span className={label}>New password</span><input type="text" value={password} onChange={(event) => setPassword(event.target.value)} minLength={8} maxLength={72} autoComplete="off" placeholder="At least 8 characters" className={field} /></label>
            <Button type="button" variant="secondary" disabled={busy || password.length < 8} onClick={() => run(() => accounts.setPassword(member.id, password), 'Password changed.')}>Set password</Button>
            <Button type="button" variant="secondary" disabled={busy} onClick={() => run(() => accounts.resendInvite(member.id), `A link to choose a password was sent to ${member.email}.`)}>Email a password link</Button>
          </div>
        </>
      )}

      {!member.deactivated && isCoordinator && (
        <div className="flex flex-wrap items-end gap-2 border-t border-slate-100 pt-3">
          <label className="min-w-0 flex-1"><span className={label}>Reports to</span>
            <select value={managerId} onChange={(event) => setManagerId(event.target.value)} className={field}>
              <option value="">Every project manager</option>
              {accounts.managers.map((manager) => <option key={manager.id} value={manager.id}>{manager.name}</option>)}
            </select>
          </label>
          <Button type="button" variant="secondary" disabled={busy || managerId === (member.managerId ?? '')} onClick={() => run(() => accounts.change(member.id, { managerId }), 'Reporting line updated.')}>Save</Button>
        </div>
      )}

      <AccountProblem error={error} />

      <div className="border-t border-slate-100 pt-3">
        {member.deactivated
          ? <Button type="button" variant="secondary" disabled={busy} onClick={() => run(() => accounts.change(member.id, { deactivated: false }), `${member.name} is active again.`)}>Reactivate</Button>
          : <Button type="button" variant="secondary" disabled={busy} onClick={() => run(() => accounts.change(member.id, { deactivated: true }), `${member.name} was deactivated.`)}>Deactivate this person</Button>}
      </div>
    </section>
  )
}
