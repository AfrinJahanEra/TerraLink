import { cn } from '@/shared/utils/cn'
import { LANGUAGES } from '@/shared/i18n/translate'
import { useT } from '@/shared/i18n/useT'

/** English or Bangla for the public pages, on the dark header bar. */
export function LanguageToggle() {
  const { language, setLanguage } = useT()
  return (
    <div role="group" aria-label="Language" className="flex rounded-lg border border-white/20 p-0.5">
      {LANGUAGES.map((item) => (
        <button
          key={item.id}
          type="button"
          lang={item.id}
          onClick={() => setLanguage(item.id)}
          aria-pressed={language === item.id}
          aria-label={item.label}
          className={cn('h-8 min-w-9 rounded-md px-2 text-[12px] font-semibold transition', language === item.id ? 'bg-white/20 text-white' : 'text-white/70 hover:bg-white/10 hover:text-white')}
        >
          {item.short}
        </button>
      ))}
    </div>
  )
}
