import assert from 'node:assert/strict'
import { test } from 'node:test'
import { reportStage, templateMessage, whatsappLink, whatsappNumber } from '../whatsapp.js'

test('Bangladeshi mobiles become 8801… in any common spelling', () => {
  for (const spelling of ['01712345678', '01712-345678', '+880 1712 345678', '8801712345678', '1712345678']) {
    assert.equal(whatsappNumber(spelling), '8801712345678', spelling)
  }
})

test('anything that is not a Bangladeshi mobile gives no WhatsApp number', () => {
  for (const contact of ['', null, 'karim@example.com', '029611111', '01212345678', '017123456789']) {
    assert.equal(whatsappNumber(contact), null, String(contact))
  }
})

test('the link carries the message encoded, Bangla included', () => {
  const link = whatsappLink('8801712345678', 'ধন্যবাদ! RPT-1 & more')
  assert.equal(link, `https://wa.me/8801712345678?text=${encodeURIComponent('ধন্যবাদ! RPT-1 & more')}`)
})

test('the stage follows the server, or the report and its tasks in the local demo', () => {
  assert.equal(reportStage({ stage: 'resolved', status: 'verified' }), 'resolved')
  assert.equal(reportStage({ status: 'pending' }), 'submitted')
  assert.equal(reportStage({ status: 'verified', tasks: [{ status: 'in_progress' }] }), 'action_taken')
  assert.equal(reportStage({ status: 'verified', tasks: [{ status: 'cancelled' }] }), 'verified')
  assert.equal(reportStage({ status: 'verified', resolved: true }), 'resolved')
  assert.equal(reportStage({ status: 'rejected' }), 'rejected')
})

test('the template names the report and lake in Bangla and English and ends with the tracking link', () => {
  const text = templateMessage({ report: { id: 'RPT-012', status: 'verified', resolved: true }, siteName: 'Dhanmondi Lake', appUrl: 'https://t.example/' })
  assert.deepEqual(text.split('\n'), [
    'আপনার রিপোর্ট RPT-012 (Dhanmondi Lake): সমস্যাটি সমাধান হয়েছে। ধন্যবাদ!',
    'Your report RPT-012 (Dhanmondi Lake): The problem has been fixed. Thank you!',
    'https://t.example/explore?report=RPT-012',
  ])
})

test('the template counts the residents who reported it, without naming them', () => {
  const report = { id: 'RPT-012', status: 'verified', followers: [{ name: 'Rina', contact: '01812345678', description: 'Bigger now' }, { name: '', description: '' }] }
  const text = templateMessage({ report, siteName: 'Dhanmondi Lake', appUrl: 'https://t.example' })
  assert.match(text, /3 জন বাসিন্দা সমস্যাটি জানিয়েছেন।/)
  assert.match(text, /3 residents reported this problem\./)
  assert.doesNotMatch(text, /Rina|01812345678|Bigger/)
  assert.doesNotMatch(templateMessage({ report: { id: 'RPT-1', status: 'pending' }, siteName: 'X', appUrl: 'https://t.example' }), /residents reported/)
})
