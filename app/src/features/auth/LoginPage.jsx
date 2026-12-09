import { AuthShell } from '@/features/auth/components/AuthShell'
import { useAuthRedirect } from '@/features/auth/hooks/useAuthRedirect'

/** Always shows the form, even when someone is already signed in; submitting replaces the current session. */
export function LoginPage() {
  const { selected, setSelected, finish, signIn, query, api, notice } = useAuthRedirect()
  return <AuthShell mode="login" api={api} notice={notice} role={selected} onRoleChange={setSelected} onSubmit={api ? signIn : finish} alternateTo={`/register${query}`} />
}
