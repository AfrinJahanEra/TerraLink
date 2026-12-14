import { AuthShell } from '@/features/auth/components/AuthShell'
import { useAuthRedirect } from '@/features/auth/hooks/useAuthRedirect'

/** Always shows the form, even when someone is already signed in; submitting replaces the current session. The role comes from the email. */
export function LoginPage() {
  const { signIn, query, api, notice } = useAuthRedirect()
  return <AuthShell mode="login" api={api} notice={notice} onSubmit={signIn} alternateTo={`/register${query}`} />
}
