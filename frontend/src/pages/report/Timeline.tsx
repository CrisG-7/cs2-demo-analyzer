import { useState } from 'react'
import { useTranslation } from 'react-i18next'

import { SectionLabel } from '@/components/SectionLabel'
import { Button } from '@/components/ui/button'
import type { RoundSummary, Section } from '@/lib/api'
import { roundTag } from '@/lib/format'
import { useIsPhone } from '@/lib/useIsPhone'
import { cn } from '@/lib/utils'

import type { ReportContext } from './ReportPage'

const SIDE_TEXT = { CT: 'text-side-ct', T: 'text-side-t' }
const SIDE_FILL = { CT: 'border-side-ct bg-side-ct', T: 'border-side-t bg-side-t' }

export function Timeline(context: ReportContext) {
  const { t } = useTranslation()
  const { report, focusName, tab } = context
  const isPhone = useIsPhone()
  const compact = isPhone && (tab === 'players' || tab === 'positions')
  const [expanded, setExpanded] = useState(false)
  const visible = !compact || expanded
  const rounds = new Map(report.rounds.map((round) => [round.round, round]))
  return (
    <section aria-labelledby="timeline-title" className="flex flex-col gap-2.5">
      {/* 手机上图例放到全部格子下面 */}
      <div className={cn('flex-wrap items-center justify-between gap-x-3 gap-y-1 md:flex', compact ? 'flex' : 'contents')}>
        <h2 id="timeline-title" className="leading-none">
          <SectionLabel>{t('timeline.title')}</SectionLabel>
        </h2>
        {compact && (
          <Button
            variant="secondary"
            aria-expanded={expanded}
            aria-controls="timeline-rounds"
            onClick={() => setExpanded(!expanded)}
          >
            {t(expanded ? 'timeline.collapse' : 'timeline.expand')}
          </Button>
        )}
        {visible && (
          <span className="text-aux wrap-anywhere text-text-3 max-md:order-last">
            {t('timeline.legend', { name: focusName })}
          </span>
        )}
      </div>
      <div id="timeline-rounds" className={visible ? 'flex flex-wrap gap-4' : 'hidden'}>
        {report.sections.map((section) => (
          <TimelineSection key={section.rounds[0]} section={section} rounds={rounds} {...context} />
        ))}
      </div>
    </section>
  )
}

type TimelineSectionProps = ReportContext & { section: Section; rounds: Map<number, RoundSummary> }

function TimelineSection({ section, rounds, focus, focusName, openRound }: TimelineSectionProps) {
  const { t } = useTranslation()
  const side = section.sides[focus]
  const label = section.overtime
    ? t('timeline.overtime', { n: section.overtime, side })
    : t(`timeline.half${section.half}`, { name: focusName, side })
  return (
    <div className="flex min-w-0 flex-col gap-1.5">
      <span className={cn('font-mono text-label-sm wrap-anywhere en:tracking-label', SIDE_TEXT[side])}>{label}</span>
      <div className="flex flex-wrap gap-1">
        {section.rounds.map((number) => {
          const round = rounds.get(number)!
          const won = round.winner === focus
          const result = round.winner === null ? t('reason.round_draw') : t(won ? 'report.won' : 'report.lost', { name: focusName })
          const description = `${roundTag(number)} ${result}`
          return (
            <button
              key={number}
              type="button"
              aria-label={round.pistol ? t('timeline.pistol', { round: description }) : description}
              onClick={(event) => openRound(number, event.currentTarget)}
              className={cn(
                'flex h-8.5 w-11 cursor-pointer items-center justify-center border font-mono text-label hover:border-text',
                won ? `${SIDE_FILL[side]} text-bg` : 'border-border-strong text-text-2',
                round.pistol && 'border-t-[3px] border-t-brand hover:border-t-brand',
              )}
            >
              {roundTag(number)}
            </button>
          )
        })}
      </div>
    </div>
  )
}
