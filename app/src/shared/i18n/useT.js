import { useContext } from 'react'
import { LanguageContext } from './context'
import { translate } from './translate'

/** `const { t } = useT()` then `t('Send report')`. Also gives the language and how to change it. */
export function useT() {
  const { language, setLanguage } = useContext(LanguageContext)
  return { t: (text) => translate(language, text), language, setLanguage }
}
