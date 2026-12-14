import { useEffect, useRef, useState } from 'react'
import { useTranslation } from 'react-i18next'
import { useLocation, useNavigate } from 'react-router'

import { SectionLabel } from '@/components/SectionLabel'
import { Button } from '@/components/ui/button'
import { startAnalysis } from '@/lib/api'
import { dateTime, mapTitle } from '@/lib/format'
import * as routes from '@/lib/routes'

import type { ReportContext } from './ReportPage'

const NAME_CLASS = 'min-w-0 font-display text-num leading-[1.2] font-semibold wrap-anywhere md:text-summary'
const FOCUS_TAG_CLASS = 'w-fit border border-brand px-1.5 py-px font-mono text-label-sm text-accent-text'

export function ReportHeader({ report, focus, opponent, focusName, opponentName, filters, tab }: ReportContext) {
  const { t, i18n } = useTranslation()
  const count = report.rounds.length
  return (
    <section className="relative overflow-hidden border-b border-border bg-bg-hero">
      <div className="page-container relative flex flex-wrap items-end justify-between gap-x-5 gap-y-3.5 py-5 md:gap-y-5 md:py-8">
        <div className="flex min-w-0 flex-col gap-2">
          <SectionLabel>
            {t('report.label', { count, time: dateTime(report.uploaded_at, i18n.language) })}
          </SectionLabel>
          <h1 className="font-display text-map-name-sm leading-[0.95] font-semibold tracking-[0.02em] wrap-anywhere md:text-map-name">
            {mapTitle(report.map)}
          </h1>
          <div className="flex flex-wrap items-baseline gap-x-2.5 gap-y-1 md:gap-x-3.5">
            <span className="inline-flex min-w-0 items-baseline gap-2">
              <span className={NAME_CLASS}>{focusName}</span>
              <span className={`${FOCUS_TAG_CLASS} shrink-0 max-md:hidden`}>{t('report.focus')}</span>
            </span>
            <span className="font-display text-score-sm leading-none font-semibold whitespace-nowrap md:text-score">
              {report.teams[focus].score}
              <span className="text-text-dim"> : </span>
              {report.teams[opponent].score}
            </span>
            <span className={`${NAME_CLASS} text-text-2`}>{opponentName}</span>
          </div>
          <span className={`${FOCUS_TAG_CLASS} wrap-anywhere md:hidden`}>
            {t('common.scouting', { name: focusName })}
          </span>
        </div>
        <SwitchTeam matchId={report.id} team={opponent} name={opponentName} filters={filters} tab={tab} />
      </div>
    </section>
  )
}

type SwitchProps = Pick<ReportContext, 'filters' | 'tab'> & {
  matchId: string
  team: ReportContext['opponent']
  name: string
}

function SwitchTeam({ matchId, team, name, filters, tab }: SwitchProps) {
  const { t } = useTranslation()
  const navigate = useNavigate()
  const location = useLocation()
  const [failed, setFailed] = useState(false)
  const pending = useRef<AbortController | null>(null)
  useEffect(() => () => pending.current?.abort(), [location, filters])

  async function switchTeam() {
    pending.current?.abort()
    const request = new AbortController()
    pending.current = request
    setFailed(false)
    try {
      const ready = await startAnalysis(matchId, team, request.signal)
      if (request.signal.aborted) return
      // 未分析的队先看进度，保留回到当前标签和筛选所需的信息。
      const to = ready ? routes.reportTabs[tab](matchId, team) : routes.analysisProgress(matchId, team)
      void navigate(to, { state: { tab, filters } })
    } catch {
      if (!request.signal.aborted) setFailed(true)
    }
  }

  return (
    <div className="flex min-w-0 flex-col items-end gap-2 max-md:w-full max-md:items-stretch">
      <Button variant="secondary" className="bg-bg-hero max-md:min-h-11" onClick={() => void switchTeam()}>
        {t('report.switch', { name })}
      </Button>
      {failed && (
        <p role="alert" className="text-aux text-danger">
          {t('common.loadFailed')}
        </p>
      )}
    </div>
  )
}
