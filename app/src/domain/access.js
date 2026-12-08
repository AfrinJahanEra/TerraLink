/**
 * What each workspace role can see and do. Navigation, route guards, page content, buttons and the
 * state functions all read from this one table, so a role never sees or does something it should not.
 *
 * "Own" permissions (marked in comments) also require the task to be assigned to the person.
 */
const MANAGER = 'manager'
const COORDINATOR = 'coordinator'

export const PERMISSIONS = {
  // Pages
  'sites.view': [MANAGER], // the Sites list and each lake's record
  'sites.review': [MANAGER],
  'map.directions': [COORDINATOR], // a map of the lakes they have open work at, with directions from where they are
  'measurement.run': [MANAGER],
  'community.view': [MANAGER],
  'tasks.view': [MANAGER, COORDINATOR], // coordinator sees own tasks only
  'budget.view': [MANAGER],
  'team.view': [MANAGER],
  'reports.view': [MANAGER],
  'assistant.use': [MANAGER, COORDINATOR],

  // Actions
  'tasks.create': [MANAGER],
  'tasks.assign': [MANAGER], // assignee, deadline, estimate, notification choices
  'tasks.progress': [COORDINATOR], // start, block, submit completion; own tasks only. Never the manager, who reviews it
  'tasks.review': [MANAGER], // approve completion, return for more work
  'tasks.cancel': [MANAGER],
  'tasks.comment': [MANAGER, COORDINATOR], // coordinator on own tasks only
  'tasks.remind': [MANAGER],
  'expenses.add': [MANAGER, COORDINATOR], // coordinator on own tasks only
  'expenses.approve': [MANAGER],
  'budget.edit': [MANAGER],
  'sites.decide': [MANAGER],
  'sites.add': [MANAGER], // add a new water body to the register
  'measurement.save': [MANAGER],
  'community.review': [MANAGER],
  'schedule.manage': [MANAGER], // create Google Calendar meetings with a Meet link
  'team.manage': [MANAGER],
  'reports.share': [MANAGER],
  'workspace.reset': [MANAGER], // restore the sample data, from Report & settings
}

export function can(roleId, permission) {
  return Boolean(PERMISSIONS[permission]?.includes(roleId))
}

/** Plain-language summary shown on the Settings tab of Report & settings. Keep it in step with PERMISSIONS above. */
export const ROLE_ACCESS = {
  manager: {
    headline: 'Decides, assigns and approves',
    can: [
      'Record a decision for each lake',
      'Verify or reject community reports',
      'Create and assign tasks',
      'Approve finished work, or send it back',
      'Approve expenses and set lake budgets',
      'Manage the team, send reports and reset sample data',
    ],
    cannot: [
      'Start or submit field work; that is the assignee’s job',
      'Assign tasks to anyone but field coordinators',
      'Submit community reports',
    ],
  },
  coordinator: {
    headline: 'Does the field work on assigned tasks',
    can: [
      'Work on your tasks',
      'Start, block and submit tasks with photos',
      'Record expenses on your tasks',
      'Get directions to your lakes',
      'Ask TerraLink Copilot',
    ],
    cannot: [
      'Create or assign tasks, or see other people’s tasks',
      'Approve work or expenses, or verify reports',
      'See lake records, reports, budgets or the team',
    ],
  },
}
