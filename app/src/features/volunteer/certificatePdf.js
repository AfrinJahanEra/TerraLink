import { verifyUrl } from '@/domain/volunteer'

const BRAND = [30, 79, 83]
const INK = [15, 23, 42]
const MUTED = [100, 116, 139]

const longDate = (iso) => new Date(iso).toLocaleDateString('en-GB', { day: 'numeric', month: 'long', year: 'numeric', timeZone: 'Asia/Dhaka' })

/**
 * Builds a certificate as a landscape A4 PDF and returns the jsPDF document. The code on it, and the address it points to,
 * are how anyone checks it is real (the public /verify page). jsPDF loads only when a certificate is downloaded.
 */
export async function buildCertificate(certificate, origin = window.location.origin) {
  const { jsPDF } = await import('jspdf')
  const doc = new jsPDF({ orientation: 'landscape', unit: 'mm', format: 'a4' })
  const width = doc.internal.pageSize.getWidth()
  const height = doc.internal.pageSize.getHeight()
  const middle = width / 2

  doc.setDrawColor(...BRAND).setLineWidth(1.6).rect(10, 10, width - 20, height - 20)
  doc.setLineWidth(0.3).rect(14, 14, width - 28, height - 28)

  doc.setTextColor(...BRAND).setFont('helvetica', 'bold').setFontSize(13).text('TERRALINK', middle, 32, { align: 'center', charSpace: 2 })
  doc.setTextColor(...MUTED).setFont('helvetica', 'normal').setFontSize(9).text('WETLAND MONITORING · DHAKA', middle, 38, { align: 'center', charSpace: 1 })

  doc.setTextColor(...INK).setFont('helvetica', 'bold').setFontSize(30).text(certificate.kind === 'milestone' ? 'Certificate of Appreciation' : 'Certificate of Contribution', middle, 62, { align: 'center' })
  doc.setTextColor(...MUTED).setFont('helvetica', 'normal').setFontSize(12).text('This certificate is proudly presented to', middle, 78, { align: 'center' })

  doc.setTextColor(...BRAND).setFont('helvetica', 'bold').setFontSize(34).text(certificate.volunteer_name, middle, 98, { align: 'center' })
  doc.setDrawColor(...BRAND).setLineWidth(0.4).line(middle - 60, 103, middle + 60, 103)

  const reason = certificate.kind === 'milestone'
    ? `for ${certificate.tasks_count} contributions to the care of Bangladesh's lakes and ponds.`
    : `for volunteering${certificate.site_name ? ` at ${certificate.site_name}` : ''} to protect Bangladesh's lakes and ponds.`
  doc.setTextColor(...INK).setFont('helvetica', 'normal').setFontSize(13).text(doc.splitTextToSize(reason, 190), middle, 116, { align: 'center' })
  doc.setTextColor(...MUTED).setFontSize(11).text(`Contribution number ${certificate.tasks_count} · issued on ${longDate(certificate.issued_at)}`, middle, 128, { align: 'center' })

  doc.setDrawColor(...MUTED).setLineWidth(0.3).line(30, 168, 100, 168)
  doc.setTextColor(...MUTED).setFontSize(9).text('TerraLink Admin', 65, 173, { align: 'center' })
  doc.setTextColor(...INK).setFont('helvetica', 'bold').setFontSize(10).text(`Verification code ${certificate.code}`, width - 30, 164, { align: 'right' })
  doc.setTextColor(...MUTED).setFont('helvetica', 'normal').setFontSize(8.5).text(`Check it at ${verifyUrl(origin, certificate.code)}`, width - 30, 170, { align: 'right' })
  return doc
}

/** Saves the certificate to the device. */
export async function downloadCertificate(certificate) {
  const doc = await buildCertificate(certificate)
  doc.save(`terralink-certificate-${certificate.code}.pdf`)
}
