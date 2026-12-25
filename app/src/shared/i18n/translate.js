import { BN } from './bn.js'

export const LANGUAGES = [{ id: 'en', label: 'English', short: 'EN' }, { id: 'bn', label: 'বাংলা', short: 'বাং' }]

/** The text in the chosen language. A string with no translation stays as written, so a gap shows English and never breaks a page. */
export function translate(language, text) {
  return language === 'bn' && Object.hasOwn(BN, text) ? BN[text] : text
}
