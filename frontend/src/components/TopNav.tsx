import { useTranslation } from 'react-i18next'
import { Link } from 'react-router'

import { LanguageSwitch } from './LanguageSwitch'

const NAME_CLASS = 'font-display text-num leading-[1.2] font-bold'

// 介绍页以外的页面，点左上角的产品名回到上传页。
export function TopNav({ atHome = false }: { atHome?: boolean }) {
  const { t } = useTranslation()
  return (
    <header className="border-b border-border">
      <div className="page-container flex items-center justify-between gap-3 py-2.5">
        {atHome ? (
          <span className={NAME_CLASS}>{t('app.name')}</span>
        ) : (
          <Link to="/upload" className={NAME_CLASS}>
            {t('app.name')}
          </Link>
        )}
        <LanguageSwitch />
      </div>
    </header>
  )
}
