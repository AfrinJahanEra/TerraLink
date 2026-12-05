import { Camera, FileText, LogOut, MapPinned } from 'lucide-react'
import { Link, NavLink, Outlet, useNavigate } from 'react-router-dom'
import { useApp } from '../../hooks/useApp'
import { cn } from '../../utils/cn'
import { Logo } from '../brand/Logo'

const navClass = ({ isActive }) => cn(
  'inline-flex h-10 items-center gap-2 whitespace-nowrap rounded-md px-2.5 text-[14px] font-semibold transition sm:px-3',
  isActive ? 'bg-brand-100 text-brand-800' : 'text-slate-700 hover:bg-slate-100 hover:text-slate-900',
)

const initialsOf = (name) => name.split(' ').map((part) => part[0]).slice(0, 2).join('')

/** Shell for the community pages. Anyone can look at the map; sending a report needs a signed-in User. */
export function PublicLayout() {
  const { role, signOut } = useApp()
  const navigate = useNavigate()
  const isUser = role?.id === 'user'

  function handleSignOut() {
    signOut()
    navigate('/explore')
  }

  return (
    <div className="flex min-h-screen flex-col bg-slate-50">
      <header className="sticky top-0 z-[900] border-b border-slate-200 bg-slate-50 text-slate-900">
        <div className="mx-auto flex h-14 max-w-[1480px] items-center gap-3 px-3 sm:px-5">
          <Link to={role ? '/explore' : '/'} aria-label={role ? 'TerraLink, back to the map' : 'TerraLink home'} className="flex shrink-0 items-center gap-2.5">
            <Logo />
          </Link>

          <nav aria-label="Community pages" className="ml-1 flex items-center gap-0.5 sm:ml-4">
            <NavLink to="/explore" className={navClass}><MapPinned size={15} />Map</NavLink>
            <NavLink to="/report" className={navClass}><Camera size={15} />Report</NavLink>
            {isUser && <NavLink to="/my-reports" className={navClass}><FileText size={15} />My reports</NavLink>}
          </nav>

          <div className="ml-auto flex items-center gap-2">
            {role ? (
              <>
                {role.staff && <Link to="/dashboard" className="inline-flex h-9 items-center rounded-md border border-slate-300 px-3 text-[14px] font-semibold text-slate-800 transition hover:border-slate-900">Workspace</Link>}
                <span className="hidden items-center gap-2.5 pl-1 md:flex">
                  <span className="grid size-8 place-items-center rounded-full bg-brand-100 text-[12px] font-bold text-brand-800">{initialsOf(role.user.name)}</span>
                  <span className="text-left leading-tight"><span className="block text-[13px] font-semibold text-slate-900">{role.user.name}</span><span className="block text-[12px] text-slate-500">{role.label}</span></span>
                </span>
                <button type="button" onClick={handleSignOut} aria-label="Sign out" title="Sign out" className="inline-flex h-10 items-center gap-2 rounded-md border border-slate-300 px-2.5 text-[14px] font-semibold text-slate-800 transition hover:border-slate-900 sm:px-3"><LogOut size={15} /><span className="hidden sm:inline">Sign out</span></button>
              </>
            ) : (
              <>
                <Link to="/login" className="inline-flex h-10 items-center px-2 text-[14px] font-semibold text-slate-700 underline-offset-4 hover:text-slate-900 hover:underline">Staff log in</Link>
                <Link to="/register?role=user" className="hidden h-10 items-center rounded-md border border-slate-300 px-3 text-[14px] font-semibold text-slate-800 transition hover:border-slate-900 sm:inline-flex">Register</Link>
              </>
            )}
          </div>
        </div>
      </header>

      <main className="mx-auto w-full max-w-[1480px] flex-1 px-3 py-4 sm:px-5 sm:py-5">
        <Outlet />
      </main>

      <footer className="border-t border-slate-200">
        <p className="mx-auto max-w-[1480px] px-3 py-3 text-[12px] leading-5 text-slate-500 sm:px-5">
          Prototype. Reports are saved to the local TerraLink workspace and are evidence for a reviewer to check, not a finding about a water body. Outlines © OpenStreetMap contributors. Satellite tiles © Esri and its data partners.
        </p>
      </footer>
    </div>
  )
}
