import { useEffect, useMemo, useState } from 'react'
import { LanguageContext } from './context'

const KEY = 'terralink.language'

function saved() {
  try {
    return window.localStorage.getItem(KEY) === 'bn' ? 'bn' : 'en'
  } catch {
    return 'en' // storage blocked: English, and the choice lasts until the page is closed
  }
}

/** The public pages' language, kept in this browser. */
export function LanguageProvider({ children }) {
  const [language, setLanguage] = useState(saved)
  useEffect(() => {
    document.documentElement.lang = language
    try { window.localStorage.setItem(KEY, language) } catch { /* the choice just is not remembered */ }
  }, [language])
  const value = useMemo(() => ({ language, setLanguage }), [language])
  return <LanguageContext.Provider value={value}>{children}</LanguageContext.Provider>
}
