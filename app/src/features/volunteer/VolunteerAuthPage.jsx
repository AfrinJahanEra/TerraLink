import { HeartHandshake } from 'lucide-react'
import { useState } from 'react'
import { Link, Navigate, useNavigate } from 'react-router-dom'
import wetlandImage from '@/assets/bangladesh-wetland-hero.jpg'
import { homePathFor } from '@/domain/roles'
import { HumanCheck } from '@/shared/components/HumanCheck'
import { Logo } from '@/shared/components/Logo'
import { api, apiMode } from '@/shared/services/api'
import { humanCheck } from '@/shared/services/humanCheck'
import { cn } from '@/shared/utils/cn'
import { useApp } from '@/store/useApp'

const input = 'mt-1.5 h-11 w-full rounded-lg border border-slate-200 bg-white px-3.5 text-sm text-slate-900 outline-none transition placeholder:text-slate-400 focus:border-brand-500 focus:ring-2 focus:ring-brand-100'
const emailPattern = /^\S+@\S+\.\S+$/

function Field({ id, label, error, hint, children }) {
  return (
    <div>
      <div className="flex items-center justify-between">
        <label htmlFor={id} className="text-xs font-semibold text-slate-700">{label}</label>
        {hint && <span className="text-[11px] text-slate-400">{hint}</span>}
      </div>
      {children}
      {error && <p role="alert" className="mt-1.5 text-[11px] font-medium text-rose-600">{error}</p>}
    </div>
  )
}

/**
 * The volunteer's own way in: "Volunteer Login" and "Sign up". Signing up only makes an account and an empty form; the admin
 * adds a volunteer to the system after the form is filled in and sent. Needs the TerraLink server (there are no demo volunteers).
 */
export function VolunteerAuthPage({ mode }) {
  const signingUp = mode === 'signup'
  const { auth, role } = useApp()
  const navigate = useNavigate()
  const [values, setValues] = useState({ name: '', email: '', password: '', agree: false })
  const [errors, setErrors] = useState({})
  const [busy, setBusy] = useState(false)
  const set = (key) => (event) => setValues((current) => ({ ...current, [key]: key === 'agree' ? event.target.checked : event.target.value }))

  if (apiMode && role?.volunteer) return <Navigate to="/volunteer" replace />

  async function submit(event) {
    event.preventDefault()
    const found = {}
    if (signingUp && values.name.trim().length < 2) found.name = 'Enter your full name.'
    if (!emailPattern.test(values.email.trim())) found.email = 'Enter a valid email address.'
    if (!values.password) found.password = signingUp ? 'Choose a password.' : 'Enter your password.'
    else if (signingUp && values.password.length < 8) found.password = 'Use at least 8 characters.'
    if (signingUp && !values.agree) found.agree = 'Please agree to continue.'
    setErrors(found)
    if (Object.keys(found).length) return
    setBusy(true)
    try {
      const email = values.email.trim()
      if (signingUp) await api.post('/public/volunteers/signup', { name: values.name.trim(), email, password: values.password, agree: true }, humanCheck.headers())
      const me = await auth.signIn(email, values.password)
      if (me) navigate(homePathFor(me.role), { replace: true })
      else setErrors({ form: auth.notice || 'You could not be signed in.' })
    } catch (error) {
      setErrors({ form: error instanceof Error ? error.message : 'That did not work. Try again.' })
    } finally {
      setBusy(false)
    }
  }

  return (
    <main className="grid min-h-svh bg-white lg:grid-cols-[1.05fr_1fr]">
      <aside className="relative hidden overflow-hidden bg-brand-950 text-white lg:flex lg:flex-col">
        <img src={wetlandImage} alt="" className="absolute inset-0 size-full object-cover opacity-90" />
        <div aria-hidden="true" className="absolute inset-0 bg-gradient-to-t from-brand-950/90 via-brand-950/35 to-brand-950/30" />
        <div className="relative flex flex-1 flex-col justify-between px-10 pb-10 pt-5 xl:px-14 xl:pb-14 xl:pt-6">
          <Link to="/" className="w-fit" aria-label="TerraLink home"><Logo inverse className="h-10" /></Link>
          <div className="max-w-lg">
            <h2 className="text-[34px] font-bold leading-[1.12] tracking-tight drop-shadow-sm xl:text-[40px]">Give your time to Dhaka&apos;s lakes.</h2>
            <p className="mt-4 max-w-md text-[15px] leading-7 text-white/85">Say where you can help. The project team assigns you, and you earn a certificate for every task you contribute to.</p>
          </div>
        </div>
      </aside>

      <section className="flex flex-col bg-slate-50 lg:bg-white">
        <div className="flex items-center justify-between bg-brand-950 px-5 py-3.5 lg:hidden">
          <Link to="/" aria-label="TerraLink home"><Logo inverse className="h-8" /></Link>
          <Link to="/" className="text-xs font-semibold text-brand-100/80 hover:text-white">Back to home</Link>
        </div>
        <div className="hidden justify-end px-10 pt-5 lg:flex"><Link to="/" className="text-xs font-semibold text-slate-500 transition hover:text-slate-900">Back to home</Link></div>

        <div className="flex flex-1 items-center justify-center px-5 py-7 sm:px-8 lg:pb-16">
          <div className="w-full max-w-[440px] rounded-2xl border border-slate-200 bg-white p-6 shadow-card sm:p-8 lg:border-0 lg:p-0 lg:shadow-none">
            <span className="inline-flex items-center gap-1.5 rounded-full bg-brand-50 px-2.5 py-1 text-[11px] font-semibold text-brand-800"><HeartHandshake size={13} />Volunteers</span>
            <h1 className="mt-3 text-2xl font-bold tracking-tight text-slate-950">{signingUp ? 'Sign up to volunteer' : 'Volunteer login'}</h1>
            <p className="mt-1 text-sm text-slate-500">{signingUp ? 'Make an account, then fill in your details and the lakes you can work at. The admin adds you after you send your request.' : 'Sign in to update your details, answer assignments and collect certificates.'}</p>

            {!apiMode ? (
              <p role="alert" className="mt-5 rounded-lg border border-amber-200 bg-amber-50 px-3.5 py-3 text-xs font-medium leading-5 text-amber-800">Volunteer accounts need the TerraLink server, which is not connected in this demo.</p>
            ) : (
              <form onSubmit={submit} noValidate className="mt-6 space-y-4">
                {signingUp && <Field id="vol-name" label="Full name" error={errors.name}><input id="vol-name" value={values.name} onChange={set('name')} autoComplete="name" placeholder="Your full name" className={input} /></Field>}
                <Field id="vol-email" label="Email" error={errors.email}><input id="vol-email" type="email" value={values.email} onChange={set('email')} autoComplete="email" placeholder="you@example.com" className={input} /></Field>
                <Field id="vol-password" label="Password" error={errors.password} hint={signingUp ? 'At least 8 characters' : ''}>
                  <input id="vol-password" type="password" value={values.password} onChange={set('password')} autoComplete={signingUp ? 'new-password' : 'current-password'} className={input} />
                </Field>
                {!signingUp && <p className="-mt-2 text-right text-xs"><Link to="/volunteer/forgot-password" className="font-semibold text-slate-500 hover:text-slate-800">Forgot your password?</Link></p>}
                {signingUp && (
                  <div>
                    <label className="flex items-start gap-2.5 text-xs leading-5 text-slate-600">
                      <input type="checkbox" checked={values.agree} onChange={set('agree')} className="mt-0.5 size-4 shrink-0 rounded border-slate-300" />
                      <span>I agree that TerraLink keeps the details I give here (name, phone, where I live, my volunteering) and shows them only to the admin and the project manager.</span>
                    </label>
                    {errors.agree && <p role="alert" className="mt-1.5 text-[11px] font-medium text-rose-600">{errors.agree}</p>}
                  </div>
                )}
                {errors.form && <p role="alert" className="text-xs font-medium text-rose-600">{errors.form}</p>}
                {signingUp && <HumanCheck />}
                <button type="submit" disabled={busy} className={cn('flex h-11 w-full items-center justify-center rounded-lg bg-brand-700 text-sm font-semibold text-white shadow-sm transition hover:bg-brand-800 disabled:opacity-60')}>
                  {busy ? (signingUp ? 'Creating your account…' : 'Signing in…') : signingUp ? 'Sign up' : 'Log in'}
                </button>
              </form>
            )}

            <div className="mt-6 flex flex-wrap items-center justify-center gap-x-4 gap-y-2 text-sm text-slate-500">
              <p>{signingUp ? 'Already signed up?' : 'New here?'} <Link to={signingUp ? '/volunteer/login' : '/volunteer/signup'} className="font-semibold text-brand-700 hover:text-brand-800">{signingUp ? 'Volunteer login' : 'Sign up to volunteer'}</Link></p>
              <span aria-hidden="true" className="hidden text-slate-300 sm:inline">·</span>
              <Link to="/login" className="font-semibold text-slate-600 hover:text-slate-900">Staff log in</Link>
            </div>
          </div>
        </div>
      </section>
    </main>
  )
}
