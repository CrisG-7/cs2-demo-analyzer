import { useTranslation } from 'react-i18next'

import { SectionLabel } from '@/components/SectionLabel'
import type { RoundSummary, Team } from '@/lib/api'
import { roundTag } from '@/lib/format'
import { cn } from '@/lib/utils'

import { useReport, type ReportContext } from './ReportPage'
import { outcome, sectionRows } from './results'

const SIDE = { CT: 'border-side-ct text-side-ct', T: 'border-side-t text-side-t' }
const FILL = { CT: 'bg-side-ct', T: 'bg-side-t' }

export function Timeline({ report, focus, focusName }: ReportContext) {
  const { t, i18n } = useTranslation()
  return (
    <section aria-labelledby="timeline-title" className="flex flex-col gap-2.5">
      <div className="flex flex-wrap items-center justify-between gap-x-3 gap-y-1">
        <h2 id="timeline-title" className="leading-none">
          <SectionLabel>▶ {i18n.language === 'zh' ? '回合回放' : 'Round replays'} · {report.rounds.length}</SectionLabel>
        </h2>
        <span className="text-aux wrap-anywhere text-text-3">
          {t('timeline.legend', { name: focusName })}
        </span>
      </div>
      <div className="flex min-w-0 gap-4 overflow-x-auto py-1">
        {sectionRows(report.rounds, report.sections).map(({ items, half, overtime, sides }) => {
          const side = sides[focus]
          return (
            <div key={items[0]?.round} className="flex shrink-0 flex-col gap-1.5" style={{ flexGrow: items.length }}>
              <span className={cn('font-mono text-label-sm wrap-anywhere en:tracking-label', SIDE[side])}>
                {overtime ? t('timeline.overtime', { n: overtime, side }) : t(`summary.half${half}`, { side })}
              </span>
              <ol className="flex gap-1">
                {items.map((item) => <Ticket key={item.round} item={item} focus={focus} />)}
              </ol>
            </div>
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
    <li className="grow"><button type="button" onClick={(e) => openReplay(item.round, e.currentTarget)}
      title={description}
      aria-label={description + ' · 2D ' + (i18n.language === 'zh' ? '回放' : 'Replay')}
      className={cn(
        'flex h-8.5 w-full min-w-11 focus-visible:-outline-offset-2 cursor-pointer hover:outline hover:outline-text max-md:h-11 flex-col items-center justify-center border font-mono text-label leading-tight',
        SIDE[side],
        result === 'won' && FILL[side] + ' text-bg',
        item.pistol && 'border-t-[3px] border-t-brand',
      )}
    >
      {round}
      {(result === 'draw' || result === 'unknown') && <span className="text-label-sm">{label}</span>}
    </button></li>
  )
}
