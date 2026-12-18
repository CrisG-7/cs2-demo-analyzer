import { useTranslation } from 'react-i18next'

import { SectionLabel } from '@/components/SectionLabel'
import { Button } from '@/components/ui/button'

import { dateTime, mapTitle } from '@/lib/format'

import type { ReportContext } from './ReportPage'

const NAME = 'min-w-0 font-display text-num leading-tight font-semibold wrap-anywhere md:text-summary'

export function ReportHeader(context: ReportContext) {
  const { report, focus, opponent, focusName, opponentName } = context
  const { t, i18n } = useTranslation()
  const count = report.rounds.length
  return (
    <section className="border-b border-border bg-bg-hero">
      <div className="page-container flex flex-col gap-3 py-4 md:flex-row md:flex-wrap md:items-center md:gap-6 md:py-5">
        <div className="min-w-0">
          <SectionLabel className="block wrap-anywhere">
            {report.id === 'example'
              ? t('report.example', { count })
              : t('report.label', { count, time: dateTime(report.uploaded_at, i18n.language) })}
          </SectionLabel>
          <h1 className="mt-1 font-display text-map-name-sm leading-[0.95] font-semibold wrap-anywhere md:text-map-name">
            {mapTitle(report.map)}
          </h1>
        </div>
        <div className="flex min-w-0 flex-wrap items-center gap-x-3 gap-y-1.5 md:gap-x-4">
          <span className="inline-flex min-w-0 items-center gap-2">
            <span className={NAME}>{focusName}</span>
            <span className="shrink-0 border border-brand px-1.5 py-px font-mono text-label-sm text-accent-text">
              {t('report.focus')}
            </span>
          </span>
          <span className="font-display text-score-sm leading-none font-semibold whitespace-nowrap md:text-score">
            {report.teams[focus].score}
            <span className="text-text-dim"> : </span>
            {report.teams[opponent].score}
          </span>
          <span className={NAME + ' text-text-2'}>{opponentName}</span>
        </div>
        <SwitchTeam {...context} />
      </div>
    </section>
  )
}

function SwitchTeam({ opponentName, switchTeam }: ReportContext) {
  const { t } = useTranslation()
  return (
    <div className="flex min-w-0 flex-col gap-2 md:ml-auto">
      <Button variant="secondary" className="gap-2 max-md:min-h-11 en:uppercase" onClick={() => void switchTeam()}>
        <svg aria-hidden="true" width="16" height="16" viewBox="0 0 16 16" stroke="currentColor" fill="none" strokeWidth="1.5" className="shrink-0">
          <path d="M1 5h13l-3.5-3.5M15 11H2l3.5 3.5" />
        </svg>
        <span className="min-w-0">{t('report.switch', { name: opponentName })}</span>
      </Button>
    </div>
  )
}
