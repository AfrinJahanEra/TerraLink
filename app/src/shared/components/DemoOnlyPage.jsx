import { Link } from 'react-router-dom'
import { Logo } from '@/shared/components/Logo'

/** What a page that needs the TerraLink server shows in the browser-only demo, instead of failing when someone tries to use it. */
export function DemoOnlyPage({ title, children }) {
  return (
    <main className="grid min-h-svh place-items-center bg-slate-50 px-5 py-10">
      <div className="w-full max-w-[440px] rounded-2xl border border-slate-200 bg-white p-6 shadow-card sm:p-8">
        <Link to="/" aria-label="TerraLink home"><Logo className="h-9" /></Link>
        <h1 className="mt-6 text-2xl font-bold tracking-tight text-slate-950">{title}</h1>
        <div className="mt-3 space-y-3 text-sm leading-6 text-slate-600">{children}</div>
        <Link to="/" className="mt-6 inline-flex h-10 items-center rounded-lg bg-brand-700 px-5 text-sm font-semibold text-white transition hover:bg-brand-800">Back to the start</Link>
      </div>
    </main>
  )
}
