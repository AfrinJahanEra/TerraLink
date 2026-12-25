import nodemailer from 'nodemailer'
import { createEmailHandler, publicEmailAccess } from '../../server/node/src/email/emailService.js'
import { authorize, overLimit } from './_access.js'

/**
 * Vercel counterpart of the local data server's POST /api/email. Same payload and response, and the same SMTP code
 * (server/node/src/email/emailService.js), so the browser code does not need a second delivery path.
 *
 * With a TerraLink server connected only a signed-in project manager may send (and at most 20 a minute); without one this is the
 * public demo, which stays off unless ALLOW_PUBLIC_DEMO_EMAIL is set and then sends only to the listed recipients (_access.js).
 */
export default async function handler(req, res) {
  if (req.method !== 'POST') {
    res.setHeader('Allow', 'POST')
    return res.status(405).json({ error: 'Method not allowed.' })
  }
  res.setHeader('Cache-Control', 'no-store')
  const who = await authorize(req, process.env)
  if (who.mode === 'server' && !who.ok) return res.status(who.status).json({ error: who.error })
  const access = publicEmailAccess(process.env)
  if (who.mode === 'demo' && !access.enabled) {
    return res.status(403).json({ error: 'Live email sending is disabled in public demo mode.' })
  }
  if (overLimit(who.key)) {
    res.setHeader('Retry-After', '60')
    return res.status(429).json({ error: 'Too many emails in a minute. Wait a little and try again.' })
  }
  try {
    const body = typeof req.body === 'string' ? JSON.parse(req.body) : (req.body ?? {})
    if (who.mode === 'demo' && !access.allows(body.to)) return res.status(403).json({ error: 'The demo can only send email to its listed recipients.' })
    const result = await createEmailHandler(process.env, nodemailer).send(body)
    res.status(200).json(result)
  } catch (error) {
    // The mail server's own wording can name the account and host; the person only needs to know it did not go.
    console.warn('The email could not be sent:', error instanceof Error ? error.message : error)
    res.status(502).json({ error: 'The email could not be sent. Check the email settings and try again.' })
  }
}
