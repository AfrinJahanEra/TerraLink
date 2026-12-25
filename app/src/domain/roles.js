import { ClipboardCheck, HeartHandshake, KeyRound, ShieldCheck } from 'lucide-react'

export const ROLES = {
  // Only with the server: the demo has no accounts, so the sign-in screen never offers this role.
  admin: {
    id: 'admin',
    label: 'Administrator',
    description: 'Make accounts, choose roles and turn sign-in on or off.',
    icon: KeyRound,
    staff: true,
    serverOnly: true,
    capabilities: ['Give people a sign-in', 'Choose each role', 'Keep the team list'],
    user: { name: 'Administrator', email: '' },
  },
  manager: {
    id: 'manager',
    label: 'Project Manager',
    description: 'Review changes, approve work, monitor budgets and reports.',
    icon: ShieldCheck,
    primary: true,
    staff: true,
    capabilities: [
      'Review and approve monitoring findings',
      'Assign work and monitor delivery',
      'Manage budgets, schedules, reports, and settings',
    ],
    user: { name: 'Nusrat Jahan', email: 'manager@terralink.demo' },
  },
  coordinator: {
    id: 'coordinator',
    label: 'Field Coordinator',
    description: 'Update assigned tasks, add inspection notes and record actual costs.',
    icon: ClipboardCheck,
    staff: true,
    capabilities: [
      'Access assigned sites and field tasks',
      'Add evidence and progress updates',
      'Record actual field expenses',
    ],
    user: { name: 'Rahim Uddin', email: 'coordinator@terralink.demo' },
  },
}

// Volunteers are not staff: they sign up themselves, have their own login and pages, and only the server knows them.
ROLES.volunteer = {
  id: 'volunteer',
  label: 'Volunteer',
  description: 'Say where you can work, ask to be added, and collect certificates.',
  icon: HeartHandshake,
  staff: false,
  volunteer: true,
  serverOnly: true,
  capabilities: ['Mark the lakes you can work at', 'Ask the admin to add you', 'Earn certificates for your contributions'],
  user: { name: 'Volunteer', email: '' },
}

export const ROLE_LIST = Object.values(ROLES).filter((role) => !role.serverOnly)

/**
 * The demo has no accounts, so the two demo emails stand in for them and the email alone decides the role, as the server does
 * with real accounts. Anything else is unknown (null), never a guess.
 */
export function demoRoleForEmail(email) {
  const wanted = String(email ?? '').trim().toLowerCase()
  if (!wanted) return null
  return ROLE_LIST.find((role) => role.user.email.toLowerCase() === wanted)?.id ?? null
}

/** Where a signed-in role lands: the manager on Reports, where new work arrives; the coordinator on their own tasks. */
export function homePathFor(roleId) {
  if (roleId === 'admin') return '/team'
  if (roleId === 'volunteer') return '/volunteer'
  return roleId === 'coordinator' ? '/tasks' : '/community'
}

// A browser reads a backslash in an address as a forward slash.
const BACKSLASH = String.fromCharCode(92)

/**
 * Accepts only in-app paths so a `next` query parameter cannot send someone to another site. A browser reads a backslash
 * as a slash and ignores a tab or line break inside the address, so "/\evil.example" and "/<tab>/evil.example" mean
 * "//evil.example". Rather than list such tricks, the value is resolved against a made-up origin and must stay on it.
 */
export function safeNextPath(value) {
  if (typeof value !== 'string' || !value.startsWith('/')) return null
  for (const character of value) {
    const code = character.codePointAt(0)
    if (character === BACKSLASH || code < 32 || code === 127) return null
  }
  try {
    const base = 'https://terralink.invalid'
    const url = new URL(value, base)
    return url.origin === base ? url.pathname + url.search + url.hash : null
  } catch {
    return null
  }
}
