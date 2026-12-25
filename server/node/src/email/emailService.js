/**
 * SMTP delivery, shared by the local data server and the Vercel function in app/api. The credentials come from
 * server/.env (or the host's environment variables) and are never bundled into the browser code.
 * The caller passes in nodemailer, so this module has no dependencies of its own and both runtimes can share it.
 *   GET  /api/email/status  -> { configured, from, missing }
 *   POST /api/email         -> { to, toName, subject, text, html, attachments: [{ filename, dataUri }], icalEvent }
 * `icalEvent` is an iCalendar REQUEST; mail apps show it as an invitation that can be added to the calendar.
 */
const emailPattern = /^[^\s@]+@[^\s@]+\.[^\s@]+$/
const demoExactDomains = new Set(['example.com', 'example.org', 'example.net', 'localhost'])
const demoDomainSuffixes = ['.demo', '.example', '.example.com', '.example.org', '.example.net', '.invalid', '.test', '.localhost']

function isDemoRecipient(address) {
  const value = String(address ?? '').trim().toLowerCase()
  const at = value.lastIndexOf('@')
  if (at <= 0 || at === value.length - 1) return false
  const domain = value.slice(at + 1)
  return demoExactDomains.has(domain) || demoDomainSuffixes.some((suffix) => domain.endsWith(suffix))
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
    async send({ to, toName, subject, text, html, attachments = [], icalEvent }) {
      if (disabled) throw new Error('Live email sending is disabled in demo mode.')
      if (!emailPattern.test(String(to ?? ''))) throw new Error('The recipient does not have a valid email address.')
      if (isDemoRecipient(to)) return { simulated: true, messageId: null, accepted: [] }
      if (!transport) throw new Error(`SMTP is not set up. Add ${missing.join(' and ')} to server/.env and restart the app.`)
      const info = await transport.sendMail({
        from: { name: fromName, address: user },
        to: toName && toName !== to ? { name: toName, address: to } : to,
        replyTo,
        subject,
        text,
        html,
        attachments: attachments.filter((item) => item?.dataUri).map((item) => ({ filename: item.filename, path: item.dataUri })),
        icalEvent: icalEvent ? { filename: 'invite.ics', method: 'REQUEST', content: icalEvent } : undefined,
      })
      return { messageId: info.messageId, accepted: info.accepted }
    },
  }
}
