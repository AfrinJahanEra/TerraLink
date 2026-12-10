import { ClipboardCheck, KeyRound, ShieldCheck } from 'lucide-react'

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

export const ROLE_LIST = Object.values(ROLES).filter((role) => !role.serverOnly)

/** Where a signed-in role lands: the manager on Reports, where new work arrives; the coordinator on their own tasks. */
export function homePathFor(roleId) {
  if (roleId === 'admin') return '/team'
  return roleId === 'coordinator' ? '/tasks' : '/community'
}

/** Accepts only in-app paths so a `next` query parameter cannot send someone to another site. */
export function safeNextPath(value) {
  return typeof value === 'string' && value.startsWith('/') && !value.startsWith('//') ? value : null
}
