/** The roles an account can have. The admin picks one per person. */
export const APP_ROLES = [
  { id: 'coordinator', label: 'Field coordinator: does the field work' },
  { id: 'manager', label: 'Project manager: reviews, assigns and approves' },
  { id: 'admin', label: 'Admin: makes accounts, sees no programme data' },
]

/** The app role a job title usually goes with, so the admin only has to change it when it is unusual. */
export const defaultAppRole = (jobTitle) => (jobTitle === 'Project Manager' ? 'manager' : jobTitle === 'Office Operator' ? 'admin' : 'coordinator')
