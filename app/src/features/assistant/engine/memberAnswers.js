/**
 * The Copilot for the admin: questions about team members and their accounts, and nothing else. The admin's browser is
 * only given the team list, so there is no programme data here to leak. Kept free of app imports so it is tested on its own.
 */
const JOB_BY_ROLE = { admin: 'Admins', manager: 'Project managers', coordinator: 'Field coordinators' }
const ROLE_WORDS = [
  ['coordinator', ['coordinator', 'field operator', 'field team', 'কোঅর্ডিনেটর']],
  ['manager', ['manager', 'ম্যানেজার']],
  ['admin', ['admin', 'অ্যাডমিন']],
]
const PROGRAMME_WORDS = ['budget', 'expense', 'cost', 'money', 'taka', 'lake', 'site', 'report', 'satellite', 'measurement', 'meeting', 'decision', 'বাজেট', 'খরচ', 'লেক', 'রিপোর্ট']
const FOLLOW_UPS = ['Who can sign in?', 'Who are the field coordinators?', 'Who is deactivated?']

const normalize = (text) => ` ${String(text).toLowerCase().replace(/[?？।!,.'’-]/g, ' ').replace(/\s+/g, ' ').trim()} `
const has = (text, words) => words.some((word) => text.includes(word))
const plural = (count, word) => `${count} ${word}${count === 1 ? '' : 's'}`

const answer = (title, rest = {}) => ({ title, lines: [], bullets: [], photos: [], followUps: FOLLOW_UPS, access: 'members', sources: ['Team register'], ...rest })

function signInText(member) {
  if (member.deactivated) return 'deactivated'
  if (!member.hasLogin) return 'no sign-in yet'
  return member.canSignIn ? `signs in as ${member.appRole}` : 'sign-in off'
}

const isCoordinator = (member) => member.appRole === 'coordinator' || (!member.appRole && member.role === 'Field Coordinator')
const ofRole = (member, role) => (role === 'coordinator' ? isCoordinator(member) : member.appRole === role || (!member.appRole && role === 'manager' && member.role === 'Project Manager'))
const line = (member) => `${member.name} · ${member.role} · ${signInText(member)}`

/** People the question names: by full name, or else by first name. */
function named(text, members) {
  const full = members.filter((member) => text.includes(normalize(member.name)))
  if (full.length) return full
  return members.filter((member) => {
    const first = normalize(member.name).trim().split(' ')[0]
    return first.length >= 3 && !['admin', 'manager', 'field', 'terralink'].includes(first) && text.includes(` ${first} `)
  })
}

function person(member, members) {
  const manager = members.find((item) => item.id === member.managerId)
  return answer(member.name, {
    bullets: [
      `Job: ${member.role}`,
      `Account: ${signInText(member)}`,
      `Email: ${member.email}`,
      `Availability: ${member.availability === 'leave' ? 'on leave' : member.availability}`,
      ...(isCoordinator(member) ? [`Open tasks: ${member.openTasks ?? 0}${member.capacity ? ` of ${member.capacity}` : ''}`, `Reports to: ${manager?.name ?? 'every project manager'}`] : []),
    ],
  })
}

const list = (title, members, empty) => answer(members.length ? title : empty, { bullets: members.map(line) })

export function answerMemberQuestion(question, members) {
  const text = normalize(question)
  const active = members.filter((member) => !member.deactivated)
  const people = named(text, members)

  if (/ report(s|ing)? to | reporting line /.test(text)) {
    const coordinators = active.filter(isCoordinator)
    const manager = people.find((member) => !isCoordinator(member))
    if (manager) {
      const own = coordinators.filter((member) => member.managerId === manager.id)
      return list(`${plural(own.length, 'field coordinator')} reporting to ${manager.name}`, own, `Nobody is set to report to ${manager.name}`)
    }
    const chosen = people.length ? people : coordinators
    return answer('Who reports to whom', { bullets: chosen.map((member) => `${member.name} → ${members.find((item) => item.id === member.managerId)?.name ?? 'every project manager'}`) })
  }

  if (/ (tl|rpt|exp) ?\d+ /.test(text) || has(text, PROGRAMME_WORDS)) {
    return answer('You do not have access to this', {
      lines: ['The admin manages team members and accounts. Lakes, reports, tasks and budgets are for the project manager.'],
      access: 'denied',
      sources: ['Access policy'],
    })
  }

  if (people.length === 1) return person(people[0], members)
  if (people.length > 1) return list(`${plural(people.length, 'person')} match that name`, people)

  if (has(text, [' deactivated', ' inactive', ' former ', ' removed '])) return list('Deactivated', members.filter((member) => member.deactivated), 'Nobody is deactivated')
  if (has(text, [' cannot sign in', ' can not sign in', ' can t sign in', ' sign in off', ' without ', ' no sign in', ' no login', ' no account'])) {
    return list('Cannot sign in', active.filter((member) => !member.hasLogin || !member.canSignIn), 'Everyone active can sign in')
  }
  if (has(text, [' sign in', ' log in', ' login', ' account'])) return list('Can sign in', active.filter((member) => member.hasLogin && member.canSignIn), 'Nobody can sign in')
  if (has(text, [' leave', ' available', ' availability', ' ছুটি'])) {
    return answer('Availability', { bullets: active.map((member) => `${member.name} — ${member.availability === 'leave' ? 'on leave' : member.availability}`) })
  }
  if (has(text, [' workload', ' busy', ' capacity', ' open task', ' free ', ' কাজের চাপ'])) {
    const coordinators = active.filter(isCoordinator)
    return answer('Field coordinators and open tasks', {
      bullets: coordinators.map((member) => `${member.name} — ${member.openTasks ?? 0}${member.capacity ? `/${member.capacity}` : ''} open`),
    })
  }
  const role = ROLE_WORDS.find(([, words]) => has(text, words))?.[0]
  if (role) return list(JOB_BY_ROLE[role], active.filter((member) => ofRole(member, role)), `No ${JOB_BY_ROLE[role].toLowerCase()} yet`)

  if (has(text, [' member', ' team', ' staff', ' everyone', ' everybody', ' who ', ' how many', ' summary', ' টিম', ' সদস্য', ' কর্মী'])) {
    return answer(`${plural(active.length, 'active member')}, ${active.filter((member) => member.canSignIn).length} can sign in`, { bullets: active.map(line) })
  }
  return answer("I didn't quite get that", { lines: ['Ask about a person by name, who can sign in, roles, availability or who reports to whom.'] })
}
