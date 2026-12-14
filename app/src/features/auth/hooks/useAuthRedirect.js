import { useNavigate, useSearchParams } from 'react-router-dom'
import { apiMode } from '@/shared/services/api'
import { demoRoleForEmail, homePathFor, ROLES, safeNextPath } from '@/domain/roles'
import { useApp } from '@/store/useApp'

/** Shared by the log in and register pages: signing in, and where to go afterwards. Nobody picks a role; the email decides it. */
export function useAuthRedirect() {
  const { selectRole, auth } = useApp()
  const [searchParams] = useSearchParams()
  const next = safeNextPath(searchParams.get('next'))
  const navigate = useNavigate()
  const query = searchParams.toString() ? `?${searchParams.toString()}` : ''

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

  /** Without the API (the demo): there are no accounts, so the email says who this is. Same result as signIn. */
  async function demoSignIn({ email }) {
    const roleId = demoRoleForEmail(email)
    if (!roleId) return `That email is not on the demo team. Use ${ROLES.manager.user.email} or ${ROLES.coordinator.user.email}.`
    selectRole(roleId)
    navigate(next ?? homePathFor(roleId))
    return ''
  }

  return { signIn: apiMode ? signIn : demoSignIn, query, api: apiMode, notice: auth.notice, dismissNotice: auth.dismissNotice }
}
