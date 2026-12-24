import nodemailer from 'nodemailer'
import { createEmailHandler } from '../../../server/node/src/email/emailService.js'

/**
 * Vercel counterpart of the local data server's GET /api/email/status, so the deployed demo
 * can report whether the SMTP settings exist. The credentials stay in the function's env.
 */
export default function handler(req, res) {
  if (req.method !== 'GET') {
    res.setHeader('Allow', 'GET')
    return res.status(405).json({ error: 'Method not allowed.' })
  }
  res.setHeader('Cache-Control', 'no-store')
  if (String(process.env.ALLOW_PUBLIC_DEMO_EMAIL ?? '').trim().toLowerCase() !== 'true') {
    return res.status(200).json({ configured: false, demoMode: true, from: '', missing: [] })
  }
  res.status(200).json(createEmailHandler(process.env, nodemailer).status())
}
