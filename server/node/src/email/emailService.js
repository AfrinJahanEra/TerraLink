import { Buffer } from 'node:buffer'

/**
 * SMTP delivery, shared by the local data server and the Vercel function in app/api. The credentials come from
 * server/.env (or the host's environment variables) and are never bundled into the browser code.
 * The caller passes in nodemailer, so this module has no dependencies of its own and both runtimes can share it.
 *   GET  /api/email/status  -> { configured, from, missing }
 *   POST /api/email         -> { to, toName, subject, text, html, attachments: [{ filename, dataUri }], icalEvent }
 * `icalEvent` is an iCalendar REQUEST; mail apps show it as an invitation that can be added to the calendar.
 */
const emailPattern = /^[^\s@,;<>"]+@[^\s@,;<>"]+\.[^\s@,;<>"]+$/
const demoExactDomains = new Set(['example.com', 'example.org', 'example.net', 'localhost'])
const demoDomainSuffixes = ['.demo', '.example', '.example.com', '.example.org', '.example.net', '.invalid', '.test', '.localhost']

function isDemoRecipient(address) {
  const value = String(address ?? '').trim().toLowerCase()
  const at = value.lastIndexOf('@')
  if (at <= 0 || at === value.length - 1) return false
  const domain = value.slice(at + 1)
  return demoExactDomains.has(domain) || demoDomainSuffixes.some((suffix) => domain.endsWith(suffix))
}

const ATTACHMENT_TYPES = new Set(['application/pdf', 'image/png', 'image/jpeg', 'image/webp'])
const MAX_ATTACHMENTS = 5
const MAX_ATTACHMENT_BYTES = 15 * 1024 * 1024

/**
 * The attached files, decoded here. nodemailer would open whatever a `path` names, so an address from the browser is never
 * handed to it: only the bytes inside a base64 data URI are, and only for the kinds of file the app sends.
 */
export function readAttachments(attachments) {
  if (attachments === undefined || attachments === null) return []
  if (!Array.isArray(attachments) || attachments.length > MAX_ATTACHMENTS) throw new Error(`An email can have up to ${MAX_ATTACHMENTS} attachments.`)
  let total = 0
  return attachments.filter((item) => item?.dataUri).map(({ filename, dataUri }) => {
    const comma = typeof dataUri === 'string' ? dataUri.indexOf(',') : -1
    // jsPDF writes `data:application/pdf;filename=generated.pdf;base64,`, so other parameters are allowed before base64.
    const [, type] = dataUri.slice?.(0, Math.max(0, comma)).match(/^data:([\w.+/-]+)(?:;[^,;]+)*;base64$/i) ?? []
    if (!ATTACHMENT_TYPES.has(type?.toLowerCase())) throw new Error('Only PDF, PNG, JPG and WebP files can be attached.')
    const content = Buffer.from(dataUri.slice(comma + 1), 'base64')
    total += content.length
    if (!content.length || total > MAX_ATTACHMENT_BYTES) throw new Error('The attachments are empty or larger than 15 MB.')
    return { filename: String(filename || 'attachment').replace(/[^\w .()-]+/g, '_').slice(0, 120), content, contentType: type.toLowerCase() }
  })
}

/** nodemailer also accepts `{ path }` and `{ href }` objects as a body, so every written part must be plain text. */
function asText(value, name) {
  if (value === undefined || value === null) return undefined
  if (typeof value !== 'string') throw new Error(`The email ${name} must be text.`)
  return value
}

/**
 * Who the public demo may write to. Anyone can call its endpoint, because the demo has no login, so sending needs both
 * ALLOW_PUBLIC_DEMO_EMAIL=true and DEMO_EMAIL_RECIPIENTS: addresses, or whole domains written as `@example.org`.
 */
export function publicEmailAccess(env) {
  const on = String(env.ALLOW_PUBLIC_DEMO_EMAIL ?? '').trim().toLowerCase() === 'true'
  const recipients = String(env.DEMO_EMAIL_RECIPIENTS ?? '').toLowerCase().split(/[\s,;]+/).filter((item) => item.includes('@'))
  return {
    enabled: on && recipients.length > 0,
    allows(to) {
      const address = String(to ?? '').trim().toLowerCase()
      return emailPattern.test(address) && recipients.some((item) => (item.startsWith('@') ? address.endsWith(item) : address === item))
    },
  }
}

export function createEmailHandler(env, nodemailer) {
  const disabled = String(env.DISABLE_LIVE_EMAIL ?? '').trim().toLowerCase() === 'true'
  const host = env.SMTP_HOST?.trim() || 'smtp.gmail.com'
  const port = Number(env.SMTP_PORT || 465)
  const user = env.SMTP_USER?.trim()
  // Gmail shows app passwords in groups of four; the spaces are not part of the password.
  const pass = env.SMTP_PASS?.replace(/\s+/g, '')
  const fromName = env.SMTP_FROM_NAME?.trim() || 'TerraLink'
  const replyTo = env.SMTP_REPLY_TO?.trim() || undefined
  const missing = [!user && 'SMTP_USER', !pass && 'SMTP_PASS'].filter(Boolean)
  const transport = disabled || missing.length ? null : nodemailer.createTransport({ host, port, secure: port === 465, auth: { user, pass } })

  return {
    status: () => (disabled
      ? { configured: false, demoMode: true, from: '', missing: [] }
      : { configured: !missing.length, from: user ?? '', missing }),
    async send({ to, toName, subject, text, html, attachments, icalEvent }) {
      if (disabled) throw new Error('Live email sending is disabled in demo mode.')
      if (!emailPattern.test(String(to ?? ''))) throw new Error('The recipient does not have a valid email address.')
      if (isDemoRecipient(to)) return { simulated: true, messageId: null, accepted: [] }
      const files = readAttachments(attachments)
      const invite = asText(icalEvent, 'invitation')
      const name = asText(toName, 'recipient name')
      if (!transport) throw new Error(`SMTP is not set up. Add ${missing.join(' and ')} to server/.env and restart the app.`)
      const info = await transport.sendMail({
        from: { name: fromName, address: user },
        to: name && name !== to ? { name, address: to } : to,
        replyTo,
        subject: asText(subject, 'subject'),
        text: asText(text, 'text'),
        html: asText(html, 'body'),
        attachments: files,
        icalEvent: invite ? { filename: 'invite.ics', method: 'REQUEST', content: invite } : undefined,
        disableFileAccess: true,
        disableUrlAccess: true,
      })
      return { messageId: info.messageId, accepted: info.accepted }
    },
  }
}
