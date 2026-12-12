import { useState } from 'react'
import { useTranslation } from 'react-i18next'
import { useLocation, useNavigate } from 'react-router'

import { SectionLabel } from '@/components/SectionLabel'
import { Button } from '@/components/ui/button'
import { startAnalysis } from '@/lib/api'
import { dateTime, mapTitle } from '@/lib/format'
import * as routes from '@/lib/routes'

import type { ReportContext } from './ReportPage'

const NAME_CLASS = 'min-w-0 font-display text-num leading-[1.2] font-semibold wrap-anywhere md:text-summary'
const FOCUS_TAG_CLASS = 'w-fit border border-accent px-1.5 py-px font-mono text-label-sm text-accent'

export function ReportHeader({ report, focus, opponent, focusName, opponentName }: ReportContext) {
  const { t, i18n } = useTranslation()
  const count = report.rounds.length
  return (
    <section className="relative overflow-hidden border-b border-border bg-bg-hero">
      <MapLines />
      <div className="page-container relative flex flex-wrap items-end justify-between gap-x-5 gap-y-3.5 py-5 md:gap-y-5 md:py-8">
        <div className="flex min-w-0 flex-col gap-2">
          <SectionLabel>
            {t('report.label', { count, time: dateTime(report.uploaded_at, i18n.language, ' ') })}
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
        <SwitchTeam matchId={report.id} team={opponent} name={opponentName} />
      </div>
    </section>
  )
}

function SwitchTeam({ matchId, team, name }: { matchId: string; team: ReportContext['opponent']; name: string }) {
  const { t } = useTranslation()
  const navigate = useNavigate()
  const onEconomy = useLocation().pathname.endsWith('/economy')
  const [failed, setFailed] = useState(false)

  async function switchTeam() {
    setFailed(false)
    try {
      const ready = await startAnalysis(matchId, team)
      // 分析过的直接打开，停在同一个标签页；没有的先看进度
      const report = onEconomy ? routes.economy(matchId, team) : routes.report(matchId, team)
      void navigate(ready ? report : routes.analysisProgress(matchId, team))
    } catch {
      setFailed(true)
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

// 比赛头部右侧的地图线稿：只是装饰，不代表具体哪张地图。
function MapLines() {
  return (
    <svg
      aria-hidden="true"
      viewBox="0 0 520 300"
      preserveAspectRatio="xMaxYMid meet"
      className="absolute top-0 right-0 h-full w-3/5 fill-none max-md:hidden"
    >
      <path
        d="M0 60H520M0 120H520M0 180H520M0 240H520M104 0V300M208 0V300M312 0V300M416 0V300"
        className="stroke-raised"
        strokeWidth="0.8"
      />
      <path d="M300 40h120v70h-50v60h80v90H300v-60h-60v-60h60z" className="stroke-border" strokeWidth="1.2" />
      <g className="fill-border font-display" fontSize="34">
        <text x="392" y="88">
          A
        </text>
        <text x="330" y="232">
          B
        </text>
      </g>
      <g className="fill-border font-mono" fontSize="9">
        <text x="250" y="140">
          T SPAWN
        </text>
        <text x="440" y="200">
          CT SPAWN
        </text>
      </g>
    </svg>
  )
}
