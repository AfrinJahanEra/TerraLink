import nodemailer from 'nodemailer'
import { createEmailHandler } from '../../server/node/src/email/emailService.js'

/**
 * Vercel counterpart of the local data server's POST /api/email. Same payload and response, and the same SMTP code
 * (server/node/src/email/emailService.js), so the browser code does not need a second delivery path.
 */
export default async function handler(req, res) {
  if (req.method !== 'POST') {
    res.setHeader('Allow', 'POST')
    return res.status(405).json({ error: 'Method not allowed.' })
  }
  res.setHeader('Cache-Control', 'no-store')
  if (String(process.env.ALLOW_PUBLIC_DEMO_EMAIL ?? '').trim().toLowerCase() !== 'true') {
    return res.status(403).json({ error: 'Live email sending is disabled in public demo mode.' })
  }
  try {
    const body = typeof req.body === 'string' ? JSON.parse(req.body) : (req.body ?? {})
    const result = await createEmailHandler(process.env, nodemailer).send(body)
    res.status(200).json(result)
  } catch (error) {
    res.status(502).json({ error: error instanceof Error ? error.message : 'The email could not be sent.' })
  }
}
