const RESERVED_EXACT = new Set(['example.com', 'example.org', 'example.net', 'localhost'])
const RESERVED_SUFFIXES = ['.demo', '.example', '.example.com', '.example.org', '.example.net', '.invalid', '.test', '.localhost']

/**
 * Returns true when an email address uses a reserved or demo domain that should never receive real mail.
 * Matches RFC 2606 / RFC 6761 domains plus the app's `.demo` addresses.
 */
export function isDemoEmail(email) {
  const value = String(email ?? '').trim().toLowerCase()
  const at = value.lastIndexOf('@')
  if (at <= 0 || at === value.length - 1) return false
  const domain = value.slice(at + 1)
  return RESERVED_EXACT.has(domain) || RESERVED_SUFFIXES.some((suffix) => domain.endsWith(suffix))
}

/**
 * Replaces real personal email addresses left over in older saved demo workspaces for built-in demo team members
 * with their safe `.demo` defaults, while preserving custom members and edits that already use demo domains.
 */
export function sanitizeDemoMembers(members, defaults) {
  if (!Array.isArray(members)) return defaults
  const defaultById = new Map(defaults.map((member) => [member.id, member]))
  return members.map((member) => {
    const seed = defaultById.get(member?.id)
    if (!seed || isDemoEmail(member.email)) return member
    return { ...member, email: seed.email }
  })
}
