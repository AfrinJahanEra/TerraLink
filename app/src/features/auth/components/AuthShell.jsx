import { useRef, useState } from 'react'
import { Link } from 'react-router-dom'
import wetlandImage from '@/assets/bangladesh-wetland-hero.png'
import { ROLE_LIST, ROLES } from '@/domain/roles'
import { cn } from '@/shared/utils/cn'
import { Logo } from '@/shared/components/Logo'

const SHORT_LABELS = {
  manager: 'Manager',
  coordinator: 'Coordinator',
}

const TAGLINES = {
  manager: 'Review reports and approve field work.',
  coordinator: 'Visit sites and record costs.',
}

const DEMO_PASSWORD = 'demo-password'
const emailPattern = /^\S+@\S+\.\S+$/

function Field({ id, label, icon: Icon, error, hint, action, children }) {
  return (
    <div>
      <div className="flex items-center justify-between">
        <label htmlFor={id} className="text-xs font-semibold text-slate-700">{label}</label>
        {hint && <span className="text-[11px] text-slate-400">{hint}</span>}
      </div>
      <div className="relative mt-1.5">
        {Icon && <Icon size={16} className="pointer-events-none absolute left-3.5 top-1/2 -translate-y-1/2 text-slate-400" />}
        {children}
        {action}
      </div>
      {error && <p role="alert" className="mt-1.5 text-[11px] font-medium text-rose-600">{error}</p>}
    </div>
  )
}

const inputClass = (hasIcon, hasError) => cn(
  'h-11 w-full rounded-lg border bg-white pr-3.5 text-sm text-slate-900 outline-none transition placeholder:text-slate-400 focus:border-brand-500 focus:ring-2 focus:ring-brand-100',
  hasIcon ? 'pl-10' : 'pl-3.5',
  hasError ? 'border-rose-300' : 'border-slate-200',
)

/**
 * Split-screen sign-in and registration layout: a wetland photo on the left, the form on the right.
 * Demo details are filled in for the chosen role, and can be edited.
 */
export function AuthShell({ mode, role, onRoleChange, onSubmit, alternateTo, api = false, notice = '' }) {
  const isRegister = mode === 'register'
  const chosen = ROLES[role]
  // With the API there are no demo details: the person signs in with their own account.
  const [email, setEmail] = useState(api ? '' : chosen.user.email)
  const [name, setName] = useState(chosen.user.name)
  const [password, setPassword] = useState(api ? '' : DEMO_PASSWORD)
  const [busy, setBusy] = useState(false)
  const [showPassword, setShowPassword] = useState(false)
  const [errors, setErrors] = useState({})
  // Demo details follow the chosen role until the person types their own.
  const edited = useRef({ email: false, name: false })

  function chooseRole(id) {
    onRoleChange(id)
    if (!edited.current.email) setEmail(ROLES[id].user.email)
    if (!edited.current.name) setName(ROLES[id].user.name)
  }

  async function submit(event) {
    event.preventDefault()
    const found = {}
    if (isRegister && name.trim().length < 2) found.name = 'Enter your full name.'
    if (!emailPattern.test(email.trim())) found.email = 'Enter a valid email address.'
    if (api ? !password : password.length < 6) found.password = api ? 'Enter your password.' : 'Use at least 6 characters.'
    setErrors(found)
    if (Object.keys(found).length) return
    if (!api) return onSubmit(event)
    setBusy(true)
    const message = await onSubmit({ email: email.trim(), password })
    setBusy(false)
    if (message) setErrors({ form: message })
  }

  const title = isRegister ? (api ? 'Accounts are created by your TerraLink admin.' : 'Create your account') : 'Welcome back'

  return (
    <main className="grid min-h-svh bg-white lg:grid-cols-[1.05fr_1fr]">
      <aside className="relative hidden overflow-hidden bg-brand-950 text-white lg:flex lg:flex-col">
        <img src={wetlandImage} alt="" className="absolute inset-0 size-full object-cover opacity-90" />
        {/* A light wash keeps the photo visible; the darker bottom edge keeps the text readable. */}
        <div aria-hidden="true" className="absolute inset-0 bg-gradient-to-t from-brand-950/90 via-brand-950/35 to-brand-950/30" />
        <div className="relative flex flex-1 flex-col justify-between px-10 pb-10 pt-5 xl:px-14 xl:pb-14 xl:pt-6">
          <Link to="/" className="w-fit" aria-label="TerraLink home"><Logo inverse className="h-10" /></Link>

          <div className="max-w-lg">
            <h2 className="text-[34px] font-bold leading-[1.12] tracking-tight drop-shadow-sm xl:text-[40px]">Protect Dhaka's ponds and lakes, together.</h2>
            <p className="mt-4 max-w-md text-[15px] leading-7 text-white/85">Residents report problems. Teams check them and get them fixed.</p>
          </div>
        </div>
      </aside>

      <section className="flex flex-col bg-slate-50 lg:bg-white">
        <div className="flex items-center justify-between bg-brand-950 px-5 py-3.5 lg:hidden">
          <Link to="/" aria-label="TerraLink home"><Logo inverse className="h-8" /></Link>
          <Link to="/" className="text-xs font-semibold text-brand-100/80 hover:text-white">Back to home</Link>
        </div>
        <div className="hidden justify-end px-10 pt-5 lg:flex">
          <Link to="/" className="text-xs font-semibold text-slate-500 transition hover:text-slate-900">Back to home</Link>
        </div>

        <div className="flex flex-1 items-center justify-center px-5 py-7 sm:px-8 lg:pb-16">
          <div className="w-full max-w-[440px] rounded-2xl border border-slate-200 bg-white p-6 shadow-card sm:p-8 lg:border-0 lg:p-0 lg:shadow-none">
            <h1 className="text-2xl font-bold tracking-tight text-slate-950">{title}</h1>
            <p className="mt-1 text-sm text-slate-500">{isRegister && api ? 'There is no sign-up. Your admin adds you to the team and sends an invite link; open it to choose a password, then sign in here.' : isRegister ? 'Staff accounts for managers and field coordinators.' : 'Staff sign-in for managers and field coordinators.'}</p>
{notice && <p role="alert" className="mt-4 rounded-lg border border-amber-200 bg-amber-50 px-3.5 py-2.5 text-xs font-medium text-amber-800">{notice}</p>}

            <form onSubmit={submit} noValidate hidden={api && isRegister} className="mt-6 space-y-4">
              <fieldset hidden={api}>
                <legend className="sr-only">I am a</legend>
                <div className="grid grid-cols-2 gap-1 rounded-lg bg-slate-100 p-1">
                  {ROLE_LIST.map((item) => {
                    const active = role === item.id
                    return (
                      <button key={item.id} type="button" onClick={() => chooseRole(item.id)} aria-pressed={active} title={item.label} className={cn('flex h-9 items-center justify-center gap-1.5 rounded-md text-[13px] font-semibold transition', active ? 'bg-white text-brand-800 shadow-sm' : 'text-slate-500 hover:text-slate-800')}>
                        {SHORT_LABELS[item.id] ?? item.label}
                      </button>
                    )
                  })}
                </div>
                <p className="mt-2 text-xs text-slate-500">{TAGLINES[role]}</p>
              </fieldset>

              {isRegister && (
                <Field id="auth-name" label="Full name" error={errors.name}>
                  <input id="auth-name" value={name} onChange={(event) => { edited.current.name = true; setName(event.target.value) }} autoComplete="name" placeholder="Your full name" className={inputClass(false, errors.name)} />
                </Field>
              )}

              <Field id="auth-email" label="Email" error={errors.email} hint={api ? '' : 'Demo details filled in'}>
                <input id="auth-email" type="email" value={email} onChange={(event) => { edited.current.email = true; setEmail(event.target.value) }} autoComplete="email" placeholder="you@example.com" className={inputClass(false, errors.email)} />
              </Field>


              <Field
                id="auth-password"
                label="Password"
                error={errors.password}
                action={<button type="button" onClick={() => setShowPassword((value) => !value)} aria-label={showPassword ? 'Hide password' : 'Show password'} className="absolute right-2 top-1/2 -translate-y-1/2 rounded-md px-2 py-1 text-xs font-semibold text-slate-500 transition hover:bg-slate-100 hover:text-slate-800">{showPassword ? 'Hide' : 'Show'}</button>}
              >
                <input id="auth-password" type={showPassword ? 'text' : 'password'} value={password} onChange={(event) => setPassword(event.target.value)} autoComplete={isRegister ? 'new-password' : 'current-password'} placeholder="At least 6 characters" className={cn(inputClass(false, errors.password), 'pr-16')} />
              </Field>

              {errors.form && <p role="alert" className="text-xs font-medium text-rose-600">{errors.form}</p>}
              <button type="submit" disabled={busy} className="flex h-11 w-full items-center justify-center gap-2 rounded-lg bg-brand-700 text-sm font-semibold text-white shadow-sm transition hover:bg-brand-800 disabled:opacity-60">
                {busy ? 'Signing in…' : isRegister ? 'Create account' : 'Log in'}
              </button>
            </form>


            <div className="mt-6 flex flex-wrap items-center justify-center gap-x-4 gap-y-2 text-sm text-slate-500">
              {api && !isRegister ? <p>No account yet? Ask your TerraLink admin.</p> : <p>{isRegister ? 'Have an account?' : 'New here?'} <Link to={alternateTo} className="font-semibold text-brand-700 transition hover:text-brand-800">{isRegister ? 'Log in' : 'Create an account'}</Link></p>}
              <span aria-hidden="true" className="hidden text-slate-300 sm:inline">·</span>
              <Link to="/report" className="font-semibold text-slate-600 transition hover:text-slate-900">Report a problem, no account needed</Link>
            </div>
          </div>
        </div>
      </section>
    </main>
  )
}
