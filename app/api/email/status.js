import nodemailer from 'nodemailer'
import { createEmailHandler, publicEmailAccess } from '../../../server/node/src/email/emailService.js'
import { authorize } from '../_access.js'

/**
 * Vercel counterpart of the local data server's GET /api/email/status, so the deployed app can report whether the SMTP settings
 * exist. The credentials stay in the function's env. With a TerraLink server connected only a signed-in manager is told anything
 * (the sender address is not for the public); without one this is the demo and answers as before.
 */
export default async function handler(req, res) {
  if (req.method !== 'GET') {
    res.setHeader('Allow', 'GET')
    return res.status(405).json({ error: 'Method not allowed.' })
  }
  res.setHeader('Cache-Control', 'no-store')
  const who = await authorize(req, process.env)
  if (who.mode === 'server') {
    if (!who.ok) return res.status(200).json({ configured: false, demoMode: false, from: '', missing: [] })
    return res.status(200).json(createEmailHandler(process.env, nodemailer).status())
  }
  if (!publicEmailAccess(process.env).enabled) {
    return res.status(200).json({ configured: false, demoMode: true, from: '', missing: [] })
  }
  res.status(200).json(createEmailHandler(process.env, nodemailer).status())
}
