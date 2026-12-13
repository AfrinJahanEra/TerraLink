/**
 * WhatsApp click-to-chat for updating a resident about their report: a wa.me link opens the manager's WhatsApp with the
 * message typed in, and the manager presses Send. Nothing is sent automatically and nothing costs money.
 */

/** A Bangladeshi mobile number in the form WhatsApp links need (8801XXXXXXXXX), or null if it is not one. */
export function whatsappNumber(contact) {
  const digits = String(contact ?? '').replace(/\D/g, '')
  const match = digits.match(/^(?:880|0)?(1[3-9]\d{8})$/)
  return match ? `880${match[1]}` : null
}

export function whatsappLink(number, message) {
  return `https://wa.me/${number}?text=${encodeURIComponent(message)}`
}

/** How far the report has got, as the resident sees it. The server sends `stage`; the local demo works it out. */
export function reportStage(report) {
  if (report.stage) return report.stage
  if (report.status === 'rejected') return 'rejected'
  if (report.resolved) return 'resolved'
  if (report.status === 'verified') return report.tasks?.some((task) => task.status !== 'cancelled') ? 'action_taken' : 'verified'
  return report.status === 'under_review' ? 'under_review' : 'submitted'
}

// Same wording as the server's fallback template (server/app/services/reporter_message.py).
const STAGE_TEXT = {
  submitted: ['আমরা আপনার রিপোর্টটি পেয়েছি এবং শীঘ্রই দেখব।', 'We have received it and will look at it soon.'],
  under_review: ['আমাদের দল রিপোর্টটি যাচাই করছে।', 'Our team is checking it now.'],
  verified: ['রিপোর্টটি যাচাই করা হয়েছে, শীঘ্রই কাজ শুরু হবে।', 'It has been verified and work will start soon.'],
  action_taken: ['আমাদের মাঠকর্মীরা কাজ শুরু করেছেন।', 'Our field team is working on it.'],
  resolved: ['সমস্যাটি সমাধান হয়েছে।', 'The problem has been fixed.'],
  rejected: ['আমরা সমস্যাটি নিশ্চিত করতে পারিনি।', 'We could not confirm the problem from this report.'],
}

/** The fixed Bangla + English update, used when no AI draft is available. */
export function templateMessage({ report, siteName, appUrl }) {
  const lake = siteName || 'the reported place'
  const [bangla, english] = STAGE_TEXT[reportStage(report)] ?? STAGE_TEXT.under_review
  // The reporter and every resident who added a photo or whose report was merged in: a number, never who they are.
  const residents = 1 + (report.followers?.length ?? 0)
  const banglaCount = residents > 1 ? ` ${residents} জন বাসিন্দা সমস্যাটি জানিয়েছেন।` : ''
  const englishCount = residents > 1 ? ` ${residents} residents reported this problem.` : ''
  return [
    `আপনার রিপোর্ট ${report.id} (${lake}): ${bangla}${banglaCount} ধন্যবাদ!`,
    `Your report ${report.id} (${lake}): ${english}${englishCount} Thank you!`,
    `${appUrl.replace(/\/$/, '')}/explore?report=${report.id}`,
  ].join('\n')
}
