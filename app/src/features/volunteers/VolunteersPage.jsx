import { useApp } from '@/store/useApp'
import { AdminVolunteers } from './AdminVolunteers'
import { ManagerVolunteers } from './ManagerVolunteers'

/**
 * Volunteers, for the two roles that work with them. The admin reviews requests and issues certificates; the project manager
 * assigns approved volunteers to lakes they marked. Both need the TerraLink server: volunteers do not exist in the demo.
 */
export function VolunteersPage() {
  const { can, role } = useApp()
  const admin = can('volunteer.review')
  return (
    <div className="animate-fade-in space-y-4 pb-8">
      <header>
        <h1 className="text-xl font-bold tracking-tight text-slate-950 sm:text-2xl">Volunteers</h1>
        <p className="mt-1 max-w-2xl text-sm text-slate-500">{admin ? 'People who signed up to volunteer. Review their requests, add them to the system, and issue certificates.' : 'Approved volunteers and the lakes they can work at. Assign them, then confirm what they contributed.'}</p>
      </header>
      {role?.id === 'admin' || role?.id === 'manager' ? (admin ? <AdminVolunteers /> : <ManagerVolunteers />) : null}
    </div>
  )
}
