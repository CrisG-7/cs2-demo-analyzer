import { useTranslation } from 'react-i18next'
import { Link, useParams } from 'react-router'

import { LanguageSwitch } from './LanguageSwitch'

export function Brand() {
  const { t } = useTranslation()
  return (
    <span className="inline-flex items-center gap-2 font-display text-name leading-none min-[361px]:text-num font-bold tracking-tight whitespace-nowrap md:text-section">
      <svg aria-hidden="true" viewBox="0 0 62 41" width="48" height="34" className="w-9 fill-brand md:w-12">
        <path d="M2 3H20L33 20.5 20 38H2L15 20.5ZM26 3H44L57 20.5 44 38H26L39 20.5Z" />
      </svg>
      <span>{t('app.name')}</span>
    </span>
  )
}

export function TopNav() {
  const { id } = useParams()
  return (
    <header className="border-b border-border">
      <div className="page-container flex items-center justify-between gap-3 py-2.5">
        <Link to={id === 'example' ? '/' : '/upload'} className="inline-flex min-h-11 items-center">
          <Brand />
        </Link>
        <LanguageSwitch />
      </div>
    </header>
  )
}
