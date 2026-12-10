import { AuthShell } from '@/features/auth/components/AuthShell'
import { useAuthRedirect } from '@/features/auth/hooks/useAuthRedirect'

/** Always shows the form, even when someone is already signed in; submitting replaces the current session. With the API there is no registering: the admin makes accounts. */
export function RegisterPage() {
  const { selected, setSelected, finish, query, api } = useAuthRedirect()
  return <AuthShell mode="register" api={api} role={selected} onRoleChange={setSelected} onSubmit={finish} alternateTo={`/login${query}`} />
}
