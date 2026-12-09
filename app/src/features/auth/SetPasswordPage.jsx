import { useEffect, useMemo, useState } from 'react'
import { Link, useNavigate } from 'react-router-dom'
import { homePathFor } from '@/domain/roles'
import { Logo } from '@/shared/components/Logo'
import { session } from '@/shared/services/api'
import { parseAuthFragment } from '@/shared/services/session'
import { useApp } from '@/store/useApp'

const input = 'mt-1.5 h-11 w-full rounded-lg border border-slate-200 bg-white px-3.5 text-sm text-slate-900 outline-none transition focus:border-brand-500 focus:ring-2 focus:ring-brand-100'

/**
 * Where an invite (or "email me a password link") lands: the link signs the person in for one step, and they choose their own
 * password here. Their admin never sees it. After it, they are signed in like anyone else and go to their home page.
 */
export function SetPasswordPage() {
  const { auth } = useApp()
  const navigate = useNavigate()
  // Read once: the tokens leave the address bar below, so a second read (React re-running an effect) would find nothing.
  const link = useMemo(() => parseAuthFragment(window.location.hash), [])
  const [password, setPassword] = useState('')
  const [confirm, setConfirm] = useState('')
  const [problem, setProblem] = useState('')
  const [busy, setBusy] = useState(false)

  useEffect(() => {
    if (!link?.access_token) return
    session.adopt(link)
    // The tokens must not stay in the address bar, the history or a screenshot.
    window.history.replaceState(null, '', window.location.pathname)
  }, [link])

  const usable = Boolean(link?.access_token) || session.isSignedIn()

  async function submit(event) {
    event.preventDefault()
    if (password.length < 8) return setProblem('Use at least 8 characters.')
    if (password !== confirm) return setProblem('The two passwords are not the same.')
    setProblem('')
    setBusy(true)
    try {
      await session.setPassword(password)
      const me = await auth.retry()
      navigate(me ? homePathFor(me.role) : '/login', { replace: true })
    } catch (error) {
      setProblem(error instanceof Error ? error.message : 'The password could not be saved.')
      setBusy(false)
    }
  }

  return (
    <main className="grid min-h-svh place-items-center bg-slate-50 px-5 py-10">
      <div className="w-full max-w-[420px] rounded-2xl border border-slate-200 bg-white p-6 shadow-card sm:p-8">
        <Link to="/" aria-label="TerraLink home"><Logo className="h-9" /></Link>
        <h1 className="mt-6 text-2xl font-bold tracking-tight text-slate-950">Choose your password</h1>
        {!usable ? (
          <>
            <p role="alert" className="mt-3 text-sm text-slate-600">{link?.error ?? 'This page needs the link from your invite email. Ask your TerraLink admin to send you a new one.'}</p>
            <Link to="/login" className="mt-5 inline-block text-sm font-semibold text-brand-700 hover:text-brand-800">Back to sign in</Link>
          </>
        ) : (
          <form onSubmit={submit} noValidate className="mt-4 space-y-4">
            <p className="text-sm text-slate-500">You will use it, with your email, to sign in to TerraLink.</p>
            <label className="block"><span className="text-xs font-semibold text-slate-700">New password</span><input type="password" value={password} onChange={(event) => setPassword(event.target.value)} autoComplete="new-password" autoFocus className={input} placeholder="At least 8 characters" /></label>
            <label className="block"><span className="text-xs font-semibold text-slate-700">Type it again</span><input type="password" value={confirm} onChange={(event) => setConfirm(event.target.value)} autoComplete="new-password" className={input} /></label>
            {problem && <p role="alert" className="text-xs font-medium text-rose-600">{problem}</p>}
            <button type="submit" disabled={busy} className="flex h-11 w-full items-center justify-center rounded-lg bg-brand-700 text-sm font-semibold text-white shadow-sm transition hover:bg-brand-800 disabled:opacity-60">{busy ? 'Saving…' : 'Save password and continue'}</button>
          </form>
        )}
      </div>
    </main>
  )
}
