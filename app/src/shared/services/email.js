import emailjs from '@emailjs/browser'
import { apiMode, session } from './api'
import { createEmailService } from './emailDelivery'

const service = createEmailService({
  env: import.meta.env,
  fetchImpl: (...args) => fetch(...args),
  emailjsSend: (...args) => emailjs.send(...args),
  apiMode,
  getToken: () => session.accessToken(),
})

export const { isDemoEmailMode, getEmailConfiguration, resolveEmailSetup, sendEmailNotification } = service

export const emailTemplates = {
  overBudget(details) {
    return sendEmailNotification({
      type: 'over_budget',
      subject: `Budget alert: ${details.site.name}`,
      message: `${details.site.name} has exceeded its planned budget. Actual: ৳${Number(details.actual).toLocaleString('en-US')}; planned: ৳${Number(details.planned).toLocaleString('en-US')}.`,
      ...details,
    })
  },
  taskComplete(details) {
    return sendEmailNotification({
      type: 'task_complete',
      subject: `Task reported complete: ${details.task.id}`,
      message: `${details.task.assignee} reported “${details.task.title}” complete for ${details.task.site}.`,
      ...details,
    })
  },
  reportSummary(details) {
    return sendEmailNotification({
      type: 'report_summary',
      subject: details.subject ?? 'TerraLink report summary',
      message: details.message ?? 'Your TerraLink monitoring summary is ready for review.',
      ...details,
    })
  },
}
