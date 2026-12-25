import { AuthShell } from '@/features/auth/components/AuthShell'
import { useAuthRedirect } from '@/features/auth/hooks/useAuthRedirect'

/** There is no sign-up: the admin makes accounts and the role comes with the email. This page only says so and points to log in. */
export function RegisterPage() {
  const { query, api } = useAuthRedirect()
  return <AuthShell mode="register" api={api} alternateTo={`/login${query}`} />
}
