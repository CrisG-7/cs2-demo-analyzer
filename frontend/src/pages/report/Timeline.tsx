import { useTranslation } from 'react-i18next'

import type { RoundSummary, Team } from '@/lib/api'
import { roundTag } from '@/lib/format'

import { useReport, type ReportContext } from './ReportPage'
import { outcome, sectionRows } from './results'

export function Timeline({ report, focus, focusName }: ReportContext) {
  const { t, i18n } = useTranslation()
  const zh = i18n.language === 'zh'
  return (
    <section aria-labelledby="timeline-title" className="report-timeline">
      <div className="timeline-bar">
        <h2 id="timeline-title">
          <span aria-hidden="true">▶</span> {zh ? '回合回放' : 'Replays'} · {t('map.rounds', { count: report.rounds.length })}
        </h2>
        <div className="timeline-key">
          <span className="text-side-ct">CT</span><span className="text-side-t">T</span>
          <span><i/>{zh ? '赢' : 'Win'}</span>
          <span><i className="lost"/>{zh ? '输' : 'Loss'}</span>
          <span><i className="pistol"/>{t('buy.pistol')}</span>
        </div>
      </div>
      <div className="timeline-track">
        {sectionRows(report.rounds, report.sections).map(({ items, half, overtime, sides }) => {
          const side = sides[focus]
          const title = overtime ? t('timeline.overtime', { n: overtime, side }) : t(`summary.half${half}`, { side })
          return (
            <ol key={items[0]?.round} style={{ flexGrow: items.length }} aria-label={focusName + ' · ' + title}>
              {items.map(item => <Ticket key={item.round} item={item} focus={focus} />)}
            </ol>
          )
        })}
      </div>
    </section>
  )
}

function Ticket({ item, focus }: { item: RoundSummary; focus: Team }) {
  const { t, i18n } = useTranslation()
  const side = item.teams[focus].side
  const result = outcome(item, focus)
  const label = t(`outcome.${result}`)
  const { openReplay } = useReport()
  const round = roundTag(item.round)
  const description = [round, side, label, item.pistol && t('buy.pistol')].filter(Boolean).join(' · ')
  return (
    <li><button type="button" onClick={(e) => openReplay(item.round, e.currentTarget)}
      title={description}
      aria-label={description + ' · 2D ' + (i18n.language === 'zh' ? '回放' : 'Replay')}
      data-side={side} data-result={result} data-pistol={item.pistol}
    >
      {round}
      {(result === 'draw' || result === 'unknown') && <span className="text-label-sm">{label}</span>}
    </button></li>
  )
}
