import { Link } from 'react-router-dom'
import { homePathFor } from '@/domain/roles'
import { useApp } from '@/store/useApp'

/** Shown for an address that is not a page, instead of silently sending people somewhere else. */
export function NotFoundPage() {
  const { role } = useApp()
  const home = role ? homePathFor(role.id) : '/'
  return (
    <main className="grid min-h-svh place-items-center bg-slate-50 px-6 text-center">
      <div className="max-w-sm">
        <p className="text-sm font-semibold text-brand-700">404</p>
        <h1 className="mt-2 text-xl font-semibold text-slate-900">This page does not exist</h1>
        <p className="mt-2 text-sm text-slate-600">The address may be mistyped, or the page may have moved.</p>
        <Link to={home} className="mt-6 inline-flex h-10 items-center rounded-lg bg-brand-700 px-5 text-sm font-semibold text-white transition hover:bg-brand-800">
          {role ? 'Back to your workspace' : 'Back to the start'}
        </Link>
      </div>
    </main>
  )
}
