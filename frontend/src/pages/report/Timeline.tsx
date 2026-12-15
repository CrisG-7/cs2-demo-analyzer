import { useTranslation } from 'react-i18next'

import { SectionLabel } from '@/components/SectionLabel'
import type { RoundSummary, Team } from '@/lib/api'
import { roundTag } from '@/lib/format'
import { cn } from '@/lib/utils'

import type { ReportContext } from './ReportPage'
import { outcome, sectionRows } from './results'

const SIDE = { CT: 'border-side-ct text-side-ct', T: 'border-side-t text-side-t' }
const FILL = { CT: 'bg-side-ct', T: 'bg-side-t' }

export function Timeline({ report, focus, focusName }: ReportContext) {
  const { t } = useTranslation()
  return (
    <section aria-labelledby="timeline-title" className="flex flex-col gap-2.5">
      <div className="flex flex-wrap items-center justify-between gap-x-3 gap-y-1">
        <h2 id="timeline-title" className="leading-none">
          <SectionLabel>{t('timeline.title')}</SectionLabel>
        </h2>
        <span className="text-aux wrap-anywhere text-text-3">
          {t('timeline.legend', { name: focusName })}
        </span>
      </div>
      <div className="flex flex-wrap gap-4">
        {sectionRows(report.rounds, report.sections).map(({ items, half, overtime, sides }) => {
          const side = sides[focus]
          return (
            <div key={items[0]?.round} className="flex min-w-0 flex-col gap-1.5">
              <span className={cn('font-mono text-label-sm wrap-anywhere en:tracking-label', SIDE[side])}>
                {overtime ? t('timeline.overtime', { n: overtime, side }) : t(`summary.half${half}`, { side })}
              </span>
              <ol className="flex flex-wrap gap-1">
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
  const { t } = useTranslation()
  const side = item.teams[focus].side
  const result = outcome(item, focus)
  const label = t(`outcome.${result}`)
  const round = roundTag(item.round)
  const description = [round, side, label, item.pistol && t('buy.pistol')].filter(Boolean).join(' · ')
  return (
    <li
      title={description}
      aria-label={description}
      className={cn(
        'flex h-8.5 min-w-11 flex-col items-center justify-center border font-mono text-label leading-tight',
        SIDE[side],
        result === 'won' && FILL[side] + ' text-bg',
        item.pistol && 'border-t-[3px] border-t-brand',
      )}
    >
      {round}
      {(result === 'draw' || result === 'unknown') && <span className="text-label-sm">{label}</span>}
    </li>
  )
}
