import { useState } from 'react'
import { useNavigate, useSearchParams } from 'react-router-dom'
import { apiMode } from '@/shared/services/api'
import { homePathFor, ROLES, safeNextPath } from '@/domain/roles'
import { useApp } from '@/store/useApp'

/** Shared by the log in and register pages: role preselection and where to go afterwards. */
export function useAuthRedirect() {
  const { selectRole, auth } = useApp()
  const [searchParams] = useSearchParams()
  const next = safeNextPath(searchParams.get('next'))
  const requestedRole = ROLES[searchParams.get('role')] ? searchParams.get('role') : null
  const [selected, setSelected] = useState(requestedRole ?? 'manager')
  const navigate = useNavigate()
  const query = searchParams.toString() ? `?${searchParams.toString()}` : ''

  async function finish(event) {
    event.preventDefault()
    selectRole(selected)
    navigate(next ?? homePathFor(selected))
  }

  /** With the API: sign in for real. Resolves to an error message to show, or '' once signed in and on the way. */
  async function signIn({ email, password }) {
    try {
      const me = await auth.signIn(email, password)
      if (!me) return '' // the notice (not on the team, unsupported role) is shown by the page
      navigate(next ?? homePathFor(me.role), { replace: true })
      return ''
    } catch (error) {
      return error instanceof Error ? error.message : 'Sign-in failed. Try again.'
    }
  }

  return { selected, setSelected, finish, signIn, query, api: apiMode, notice: auth.notice, dismissNotice: auth.dismissNotice }
}
