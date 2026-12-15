/**
 * What each workspace role can see and do. Navigation, route guards, page content, buttons and the
 * state functions all read from this one table, so a role never sees or does something it should not.
 *
 * "Own" permissions (marked in comments) also require the task to be assigned to the person.
 */
const ADMIN = 'admin' // makes accounts and runs the team list; never sees the programme's work or money
const MANAGER = 'manager'
const COORDINATOR = 'coordinator'
const VOLUNTEER = 'volunteer' // signs up, says where they can work, and works where the project manager assigns them

export const PERMISSIONS = {
  // Pages
  'sites.view': [MANAGER], // the Sites list and each lake's record
  'sites.review': [MANAGER],
  'map.directions': [COORDINATOR], // a map of the lakes they have open work at, with directions from where they are
  'measurement.run': [MANAGER],
  'community.view': [MANAGER],
  'tasks.view': [MANAGER, COORDINATOR], // coordinator sees own tasks only
  'budget.view': [MANAGER],
  'team.view': [ADMIN, MANAGER],
  'reports.view': [MANAGER],
  'assistant.use': [ADMIN, MANAGER, COORDINATOR], // the admin asks about members only
  'atlas.view': [ADMIN, MANAGER, COORDINATOR, VOLUNTEER], // the water atlas; also open to visitors without an account
  'volunteer.profile': [VOLUNTEER], // their own form, sites, request, assignments and certificates
  'volunteer.review': [ADMIN], // approve or reject a volunteer, suspend them
  'volunteer.view': [ADMIN, MANAGER], // approved volunteers and where they can work
  'volunteer.assign': [MANAGER], // put an approved volunteer on a lake they are available or interested at
  'certificates.issue': [ADMIN],
  // The document library the assistant answers from (server/docs/DOCUMENT_SEARCH.md): public PDFs only.
  'docs.manage': [ADMIN], // the live /docs page: switch it on or off, schedule it, edit its sections and team
  'documents.manage': [ADMIN], // add, retry and remove documents; anyone who may ask the assistant can read them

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
  'team.manage': [ADMIN, MANAGER],
  'accounts.manage': [ADMIN], // add and invite people, turn sign-in on or off, set the role and password, deactivate
  'community.enter': [MANAGER], // enter a report for a resident who has no smartphone
  'satellite_waste.review': [MANAGER], // confirm or dismiss what the satellite model found
  'reports.share': [MANAGER],
  'workspace.reset': [MANAGER], // restore the sample data, from Report & settings
}

export function can(roleId, permission) {
  return Boolean(PERMISSIONS[permission]?.includes(roleId))
}

/** Plain-language summary shown on the Settings tab of Report & settings. Keep it in step with PERMISSIONS above. */
export const ROLE_ACCESS = {
  volunteer: {
    headline: 'Offers time and works where the project manager assigns',
    can: [
      'Fill in your details, experience and where you live',
      'Say which lakes you are available or interested to work at, and change it any time',
      'Ask the admin to add you to the system',
      'Accept or decline assignments, and collect certificates for the tasks you contribute to',
    ],
    cannot: [
      'See tasks, budgets, reports or the team',
      'Be assigned to a lake you did not mark',
    ],
  },
  admin: {
    headline: 'Makes accounts and keeps the team list',
    can: [
      'Give someone a sign-in, by invite link or a temporary password',
      'Choose each person’s role, and turn their sign-in on or off',
      'Add and invite people, and deactivate team records',
      'Ask TerraLink Copilot about team members',
    ],
    cannot: [
      'See tasks, lakes, reports or budgets',
      'Change your own access; another admin does that',
    ],
  },
  manager: {
    headline: 'Decides, assigns and approves',
    can: [
      'Record a decision for each lake',
      'Verify or reject community reports',
      'Create and assign tasks',
      'Approve finished work, or send it back',
      'Approve expenses and set lake budgets',
      'Update the team’s details, send reports and reset sample data',
    ],
    cannot: [
      'Start or submit field work; that is the assignee’s job',
      'Assign tasks to anyone but field coordinators',
      'Submit community reports',
      'Add or invite people; only the admin does that',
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
