import { api, apiMode } from '@/shared/services/api'
import { templateMessage } from '../utils/whatsapp'

/**
 * A draft WhatsApp update for the resident. With the server, Gemini writes it from the report's facts (never the
 * reporter's details) and the server falls back to its template; without the server, the same template is used here.
 * Resolves with `{ message, source, can_send }`: source is 'ai' or 'template', and can_send is true when the server can
 * send it through n8n (n8n/README.md). The local demo never sends.
 */
export async function draftReporterMessage(report, siteName) {
  if (apiMode) return api.post(`/reports/${encodeURIComponent(report.id)}/reporter-message`)
  return { message: templateMessage({ report, siteName, appUrl: window.location.origin }), source: 'template', can_send: false }
}

/** Hands the message the manager has read to the server, whose worker passes it to n8n to send on WhatsApp. */
export async function sendReporterMessage(report, message) {
  return api.post(`/reports/${encodeURIComponent(report.id)}/whatsapp`, { message })
}
