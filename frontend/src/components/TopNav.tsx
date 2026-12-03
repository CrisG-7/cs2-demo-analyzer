import { useTranslation } from 'react-i18next'

import { LanguageSwitch } from './LanguageSwitch'

export function TopNav() {
  const { t } = useTranslation()
  return (
    <header className="border-b border-border">
      <div className="page-container flex items-center justify-between gap-3 py-2.5">
        <span className="font-display text-num leading-[1.2] font-bold">{t('app.name')}</span>
        <LanguageSwitch />
      </div>
    </header>
  )
}
