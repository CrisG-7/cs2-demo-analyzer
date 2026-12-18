import { type ReactNode, useRef, useState } from 'react'
import { useTranslation } from 'react-i18next'

import { Card } from '@/components/ui/card'
import { ReplayButton } from '../ReplayButton'
import { roundTag } from '@/lib/format'
import { useReport } from '../ReportPage'
import { outcome } from '../results'
import { revealPanel, type useMap } from './MapPanel'
import { type Group, type MapRound, percent, routePath } from './model'
import { Coverage, PanelHeading, Ratio } from './shared'

export function useSelection(map: ReturnType<typeof useMap>, initial?: string) {
  const panel = useRef<HTMLElement>(null)
  const [selected, select] = useState(initial)

  function reset() {
    select(undefined)
    map.setHidden(false)
  }

  function pick(key: string, floors: string[] = []) {
    if (key === selected) reset()
    else {
      select(key)
      map.setHidden(false)
      if (floors.length && !floors.includes(map.floor ?? '')) map.setFloor(floors[0])
    }
    requestAnimationFrame(() => revealPanel(panel.current))
  }

  return { panel, selected, pick, reset }
}

type Props = {
  selection: ReturnType<typeof useSelection>
  groups: Group[]
  total: number
  known: number
  title: string
  hint: ReactNode
  measures?: { title: string; count: number }[]
  note: string
  name: (group: Group) => string
  choose: (group: Group) => void
  details: (row: MapRound) => ReactNode
  footer?: ReactNode
}

export function RoundRows({ group, details }: { group: Group; details: Props['details'] }) {
  const { t } = useTranslation()
  const { focus, opponent, openRound, filters: { side } } = useReport()
  const [current, setCurrent] = useState<number>()
  const wins = group.rows.filter((r) => r.winner === focus).length
  const losses = group.rows.filter((r) => r.winner === opponent).length
  const ties = group.rows.filter((r) => outcome(r, focus) === 'draw').length
  const unknown = group.rows.length - wins - losses - ties
  return (
    <>
      <p className="map-note map-section">
        {t('map.rounds', { count: group.rows.length })} · {t('map.record', { wins, losses })}
        {!!ties && ' · ' + t('map.ties', { count: ties })}
        {!!unknown && ' · ' + t('outcome.unknown') + ' ' + unknown}
      </p>
      {group.rows.map((row) => (
        <div key={row.round} className="flex items-stretch">
        <button type="button" className="map-line min-w-0 flex-1" aria-current={current === row.round}
          onClick={(e) => {
            setCurrent(row.round)
            openRound(row.round, e.currentTarget, side === 'CT' ? 'ct' : 'entry')
          }}>
          <b className="map-ink shrink-0 font-mono whitespace-nowrap">{roundTag(row.round)}</b>
          <span className="grid min-w-0 flex-1 gap-2">{details(row)}</span>
          <span>{t(`outcome.${outcome(row, focus)}`)}</span>
          <span className="map-chevron" aria-hidden="true">↗</span>
        </button>
        {side === 'T' && routePath(row.entry) && <ReplayButton round={row.round} />}
        </div>
      ))}
    </>
  )
}

export function GroupRows<T extends Group>({ groups, known, name, choose }: {
  groups: T[]
  known: number
  name: (group: T) => string
  choose: (group: T) => void
}) {
  const { t } = useTranslation()
  return groups.map((group) => {
    const count = group.rows.length
    const missing = group.key === 'missing'
    return (
      <button key={group.key} type="button" className="map-line" disabled={!count} onClick={() => choose(group)}>
        <span className="min-w-0 flex-1">
          <strong>{name(group)}</strong>
          {missing ? <span className="map-note block">{group.rows.map((r) => roundTag(r.round)).join(' · ')}</span>
            : !!known && <span className="mt-2 block h-0.75 bg-border-strong">
              <span className="map-bar" style={{ width: percent(count, known) }} />
            </span>}
        </span>
        {missing ? <span className="map-stat">{t('map.rounds', { count })}</span>
          : <Ratio count={count} total={known} />}
        <span className="map-chevron" aria-hidden="true">{count ? '›' : null}</span>
      </button>
    )
  })
}

// 前压和路线共用选项、进度条和逐局列表。前压始终只下钻一层。
export function Distribution({ selection, groups, total, known, title, hint, measures, note, name, choose, details, footer }: Props) {
  const { t } = useTranslation()
  const active = groups.find((g) => g.key === selection.selected)
  return (
    <Card className="map-card scroll-mt-3" ref={selection.panel} tabIndex={-1} aria-live="polite">
      <PanelHeading title={active ? name(active) : title}>
        {active ? (
          <button type="button" className="map-link" onClick={() => selection.pick(active.key)}>
            <span aria-hidden="true">← </span>{t('map.zones')}
          </button>
        ) : <span className="map-note">{hint}</span>}
      </PanelHeading>
      <Coverage known={known} total={total} />
      {active ? (
        <>
          <RoundRows key={active.key} group={active} details={details} />
          {footer}
        </>
      ) : (
        <>
          {measures && (
            <div className="map-section grid grid-cols-3 gap-3">
              {measures.map(({ title, count }) => (
                <div className="flex flex-col gap-1" key={title}>
                  <span className="map-note">{title}</span>
                  <strong className="font-display text-score-sm leading-none">{known ? count : '—'}</strong>
                  <span className="map-stat">{percent(count, known)}</span>
                </div>
              ))}
            </div>
          )}
          <GroupRows groups={groups} known={known} choose={choose} name={name} />
          <p className="map-section map-note">{note}</p>
        </>
      )}
    </Card>
  )
}
