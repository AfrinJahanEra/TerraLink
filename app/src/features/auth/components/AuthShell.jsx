import { useState } from 'react'
import { Link } from 'react-router-dom'
import wetlandImage from '@/assets/bangladesh-wetland-hero.jpg'
import { ROLES } from '@/domain/roles'
import { cn } from '@/shared/utils/cn'
import { Logo } from '@/shared/components/Logo'

const DEMO_EMAILS = [ROLES.manager.user.email, ROLES.coordinator.user.email]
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
 * Split-screen sign-in layout: a wetland photo on the left, the form on the right. Nobody chooses a role here: with the API the
 * account decides it, and in the demo the email does. The register page only explains that accounts come from the admin.
 */
export function AuthShell({ mode, onSubmit, alternateTo, api = false, notice = '' }) {
  const isRegister = mode === 'register'
  // With the API there are no demo details: the person signs in with their own account.
  const [email, setEmail] = useState(api ? '' : DEMO_EMAILS[0])
  const [password, setPassword] = useState(api ? '' : DEMO_PASSWORD)
  const [busy, setBusy] = useState(false)
  const [showPassword, setShowPassword] = useState(false)
  const [errors, setErrors] = useState({})

  async function submit(event) {
    event.preventDefault()
    const found = {}
    if (!emailPattern.test(email.trim())) found.email = 'Enter a valid email address.'
    if (api ? !password : password.length < 6) found.password = api ? 'Enter your password.' : 'Use at least 6 characters.'
    setErrors(found)
    if (Object.keys(found).length) return
    setBusy(true)
    const message = await onSubmit({ email: email.trim(), password })
    setBusy(false)
    if (message) setErrors({ form: message })
  }

  const title = isRegister ? 'Accounts are created by your TerraLink admin.' : 'Welcome back'
  const subtitle = isRegister
    ? (api ? 'There is no sign-up. Your admin adds you to the team and sends an invite link; open it to choose a password, then sign in here.' : 'There is no sign-up on the demo site. Log in with one of the demo emails; the email decides the role.')
    : (api ? 'Staff sign-in. Use the email your admin added; your role comes with it.' : 'Demo sign-in. Your email decides your role.')

  const note = isRegister ? <>Have an account? <Link to={alternateTo} className="font-semibold text-brand-700 transition hover:text-brand-800">Log in</Link></> : api ? 'No account yet? Ask your TerraLink admin.' : null

  return (
    <main className="grid min-h-svh bg-white lg:grid-cols-[1.05fr_1fr]">
      <aside className="relative hidden overflow-hidden bg-brand-950 text-white lg:flex lg:flex-col">
        <img src={wetlandImage} alt="" className="absolute inset-0 size-full object-cover opacity-90" />
        {/* A light wash keeps the photo visible; the darker bottom edge keeps the text readable. */}
        <div aria-hidden="true" className="absolute inset-0 bg-gradient-to-t from-brand-950/90 via-brand-950/35 to-brand-950/30" />
        <div className="relative flex flex-1 flex-col justify-between px-10 pb-10 pt-5 xl:px-14 xl:pb-14 xl:pt-6">
          <Link to="/" className="w-fit" aria-label="TerraLink home"><Logo inverse className="h-10" /></Link>

          <div className="max-w-lg">
            <h2 className="text-[34px] font-bold leading-[1.12] tracking-tight drop-shadow-sm xl:text-[40px]">Protect Bangladesh's ponds and lakes, together.</h2>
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
            <p className="mt-1 text-sm text-slate-500">{subtitle}</p>
            {notice && <p role="alert" className="mt-4 rounded-lg border border-amber-200 bg-amber-50 px-3.5 py-2.5 text-xs font-medium text-amber-800">{notice}</p>}

            <form onSubmit={submit} noValidate hidden={isRegister} className="mt-6 space-y-4">
              <Field id="auth-email" label="Email" error={errors.email} hint={api ? '' : 'Demo details filled in'}>
                <input id="auth-email" type="email" value={email} onChange={(event) => setEmail(event.target.value)} autoComplete="email" placeholder="you@example.com" className={inputClass(false, errors.email)} />
              </Field>
              {!api && (
                <p className="-mt-1 text-xs leading-5 text-slate-500">
                  Demo emails:{' '}
                  {DEMO_EMAILS.map((demo, index) => (
                    <span key={demo}>
                      {index > 0 && ' or '}
                      <button type="button" onClick={() => setEmail(demo)} className="font-semibold text-brand-700 hover:text-brand-800">{demo}</button>
                    </span>
                  ))}
                  . Any password of 6 or more characters works.
                </p>
              )}

              <Field
                id="auth-password"
                label="Password"
                error={errors.password}
                action={<button type="button" onClick={() => setShowPassword((value) => !value)} aria-label={showPassword ? 'Hide password' : 'Show password'} className="absolute right-2 top-1/2 -translate-y-1/2 rounded-md px-2 py-1 text-xs font-semibold text-slate-500 transition hover:bg-slate-100 hover:text-slate-800">{showPassword ? 'Hide' : 'Show'}</button>}
              >
                <input id="auth-password" type={showPassword ? 'text' : 'password'} value={password} onChange={(event) => setPassword(event.target.value)} autoComplete="current-password" placeholder={api ? 'Your password' : 'At least 6 characters'} className={cn(inputClass(false, errors.password), 'pr-16')} />
              </Field>

              {api && <p className="-mt-1 text-right text-xs"><Link to="/forgot-password" className="font-semibold text-slate-500 hover:text-slate-800">Forgot your password?</Link></p>}
              {errors.form && <p role="alert" className="text-xs font-medium text-rose-600">{errors.form}</p>}
              <button type="submit" disabled={busy} className="flex h-11 w-full items-center justify-center gap-2 rounded-lg bg-brand-700 text-sm font-semibold text-white shadow-sm transition hover:bg-brand-800 disabled:opacity-60">
                {busy ? 'Signing in…' : 'Log in'}
              </button>
            </form>

            <div className="mt-6 flex flex-wrap items-center justify-center gap-x-4 gap-y-2 text-sm text-slate-500">
              {note && <><p>{note}</p><span aria-hidden="true" className="hidden text-slate-300 sm:inline">·</span></>}
              <Link to="/report" className="font-semibold text-slate-600 transition hover:text-slate-900">Report a problem, no account needed</Link>
            </div>
          </div>
        </div>
      </section>
    </main>
  )
}
