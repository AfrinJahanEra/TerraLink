import { useState } from 'react'
import { Link } from 'react-router-dom'
import { Logo } from '@/shared/components/Logo'
import { session } from '@/shared/services/api'

const input = 'mt-1.5 h-11 w-full rounded-lg border border-slate-200 bg-white px-3.5 text-sm text-slate-900 outline-none transition focus:border-brand-500 focus:ring-2 focus:ring-brand-100'

/**
 * "I forgot my password". The server emails a link that signs the person in so they can choose a new one (the page they land
 * on is the same one an invite uses). The answer is the same whether or not the email has an account, so it cannot be used to
 * find out who has one.
 */
export function ForgotPasswordPage({ back = '/login' }) {
  const [email, setEmail] = useState('')
  const [state, setState] = useState({ busy: false, sent: false, problem: '' })

  async function submit(event) {
    event.preventDefault()
    if (!/^\S+@\S+\.\S+$/.test(email.trim())) return setState({ busy: false, sent: false, problem: 'Enter the email you sign in with.' })
    setState({ busy: true, sent: false, problem: '' })
    try {
      await session.recover(email.trim().toLowerCase(), `${window.location.origin}/`)
      setState({ busy: false, sent: true, problem: '' })
    } catch (error) {
      setState({ busy: false, sent: false, problem: error instanceof Error ? error.message : 'The request could not be sent. Try again.' })
    }
  }

  return (
    <main className="grid min-h-svh place-items-center bg-slate-50 px-5 py-10">
      <div className="w-full max-w-[420px] rounded-2xl border border-slate-200 bg-white p-6 shadow-card sm:p-8">
        <Link to="/" aria-label="TerraLink home"><Logo className="h-9" /></Link>
        <h1 className="mt-6 text-2xl font-bold tracking-tight text-slate-950">Forgot your password?</h1>
        {state.sent ? (
          <>
            <p role="status" className="mt-3 text-sm text-slate-600">If that email has a TerraLink account, a link to choose a new password is on its way. It can take a few minutes; check the spam folder too.</p>
            <Link to={back} className="mt-5 inline-block text-sm font-semibold text-brand-700 hover:text-brand-800">Back to sign in</Link>
          </>
        ) : (
          <form onSubmit={submit} noValidate className="mt-4 space-y-4">
            <p className="text-sm text-slate-500">Enter your email and we will send you a link to choose a new one.</p>
            <label className="block">
              <span className="text-xs font-semibold text-slate-700">Email</span>
              <input type="email" value={email} onChange={(event) => setEmail(event.target.value)} autoComplete="email" placeholder="you@example.com" className={input} />
            </label>
            {state.problem && <p role="alert" className="text-xs font-medium text-rose-600">{state.problem}</p>}
            <button type="submit" disabled={state.busy} className="flex h-11 w-full items-center justify-center rounded-lg bg-brand-700 text-sm font-semibold text-white shadow-sm transition hover:bg-brand-800 disabled:opacity-60">{state.busy ? 'Sending…' : 'Send the link'}</button>
            <Link to={back} className="block text-center text-sm font-semibold text-slate-500 hover:text-slate-800">Back to sign in</Link>
          </form>
        )}
      </div>
    </main>
  )
}
