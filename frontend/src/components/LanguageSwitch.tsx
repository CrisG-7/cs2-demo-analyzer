import { useTranslation } from 'react-i18next'

import { Button } from '@/components/ui/button'
import { switchLocale } from '@/i18n'
import type { Locale } from '@/i18n/locale'

const OPTIONS: { locale: Locale; text: string; name: string }[] = [
  { locale: 'zh', text: 'language.zhShort', name: 'language.zhName' },
  { locale: 'en', text: 'language.enShort', name: 'language.enName' },
]

export function LanguageSwitch() {
  const { t, i18n } = useTranslation()

  return (
    <div role="group" aria-label={t('language.group')} className="flex divide-x divide-border-strong border border-border-strong">
      {OPTIONS.map(({ locale, text, name }) => (
        <Button
          variant="segment"
          key={locale}
          aria-label={t(name)}
          aria-pressed={i18n.language === locale}
          onClick={() => switchLocale(locale)}
        >
          {t(text)}
        </Button>
      ))}
    </div>
  )
}
