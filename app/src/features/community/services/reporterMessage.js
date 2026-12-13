import { api, apiMode } from '@/shared/services/api'
import { templateMessage } from '../utils/whatsapp'

/**
 * A draft WhatsApp update for the resident. With the server, Gemini writes it from the report's facts (never the
 * reporter's details) and the server falls back to its template; without the server, the same template is used here.
 * Resolves with `{ message, source }`, where source is 'ai' or 'template'.
 */
export async function draftReporterMessage(report, siteName) {
  if (apiMode) return api.post(`/reports/${encodeURIComponent(report.id)}/reporter-message`)
  return { message: templateMessage({ report, siteName, appUrl: window.location.origin }), source: 'template' }
}
