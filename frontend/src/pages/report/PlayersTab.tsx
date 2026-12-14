import { Fragment, type ReactNode, useLayoutEffect, useRef } from 'react'
import { useTranslation } from 'react-i18next'
import { useLocation } from 'react-router'

import { SectionLabel } from '@/components/SectionLabel'
import { Card } from '@/components/ui/card'
import type { Habit, PlayerCard } from '@/lib/advanced'
import { useIsPhone } from '@/lib/useIsPhone'
import { cn } from '@/lib/utils'

import { emptyPosition, emptyUtility, sortedZones, utilityRows } from './playerRows'
import { useLabel } from './positions/shared'
import { useReport } from './ReportPage'
import { RoundLinks } from './RoundButton'

const ratio = (value: number, total: number) => total ? `${value} / ${total}` : '—'

export function PlayersTab() {
  const { t } = useTranslation()
  const { report, focusName, playerId, selectPlayer } = useReport()
  const { players, advanced, rounds } = report
  const phone = useIsPhone()
  const { state, key } = useLocation()
  const card = useRef<HTMLButtonElement>(null)
  const selected = players.find((p) => p.id === playerId)

  // 从雷达进入时把真实的卡片移入视口，并让键盘接着在该处操作。
  useLayoutEffect(() => {
    if (state?.fromMap) {
      card.current?.focus({ preventScroll: true })
      card.current?.scrollIntoView({ block: 'start' })
    }
  }, [key, state])

  const details = selected && (
    <Habits key={selected.id} player={selected} habit={advanced.habits[selected.id]} />
  )

  return (
    <section className="flex min-w-0 flex-col gap-4">
      <div className="flex flex-wrap items-baseline justify-between gap-3">
        <h2 className="font-display text-section leading-tight font-semibold wrap-anywhere">
          {t('player.title', { name: focusName })}
        </h2>
        <SectionLabel>
          {t('player.total', { count: players.length })} · {t('map.rounds', { count: rounds.length })}
        </SectionLabel>
      </div>
      {advanced.legacy && <p className="text-aux text-text-2">{t('player.legacy')}</p>}
      <div className="grid grid-cols-1 gap-3 md:grid-cols-2 lg:grid-cols-5">
        {players.map((player) => {
          const active = player.id === playerId
          return (
            <Fragment key={player.id}>
              <button
                type="button"
                ref={active ? card : undefined}
                aria-pressed={active}
                aria-controls={active ? 'player-detail' : undefined}
                className={cn(
                  'flex min-w-0 scroll-mt-4 cursor-pointer flex-col gap-2.5 border border-b-3 p-3.5 text-left wrap-anywhere',
                  'hover:border-brand hover:bg-raised motion-safe:transition-colors motion-safe:duration-150',
                  'md:row-span-4 md:grid md:grid-rows-subgrid',
                  active ? 'border-brand bg-raised' : 'border-border bg-panel',
                )}
                onClick={() => {
                  if (active) return
                  selectPlayer(player.id)
                  // 收起前一人的详情后，后续卡片的位置可能向上移动一整屏。
                  if (phone) requestAnimationFrame(() => card.current?.scrollIntoView({ block: 'start' }))
                }}
              >
                <Summary player={player} active={active} />
              </button>
              {phone && active && details}
            </Fragment>
          )
        })}
      </div>
      {!phone && details}
    </section>
  )
}

function Summary({ player: p, active }: { player: PlayerCard; active: boolean }) {
  const { t } = useTranslation()
  const place = useLabel()
  const { report } = useReport()
  const habit = report.advanced.habits[p.id]
  const sniper = p.sniper === null ? t('map.missing') : ratio(p.sniper, p.observed)
  const empty = emptyUtility(habit)
  const position = emptyPosition(habit)
  return (
    <>
      <span className="flex items-start justify-between gap-1.5">
        <strong className="min-w-0 font-display text-num leading-tight font-semibold uppercase">{p.name}</strong>
        <span aria-hidden="true" className={active ? 'text-accent-text' : 'text-text-3'}>{active ? '⌄' : '›'}</span>
      </span>
      <span className="text-label text-text-2">
        {t(`player.role.${p.role}`, { count: p.openers })}
      </span>
      <span className="grid grid-cols-2 gap-2">
        <Opening label={t('player.kills')} count={p.kills} />
        <Opening label={t('player.deaths')} count={p.deaths} />
      </span>
      <span className="flex flex-col gap-1.5 border-t border-border-strong pt-2.5">
        {p.zones.length ? p.zones.map((zone) => (
          <Line key={zone} label={`CT · ${place(zone)}`} value={ratio(p.held, p.located)} ct />
        )) : <Line label={t('player.holds')} value={position === '—' ? position : t(position)} ct />}
        <Line label={t('player.sniper')} value={sniper} />
        {p.utility.length ? p.utility.map((type) => (
          <Line key={type} label={t(`player.types.${type}`)} value={ratio(p.used, p.recorded[type])} />
        )) : empty === 'player.unused' ? (
          <Line label={t('player.unused')} />
        ) : <Line label={t('player.utility')} value={empty === '—' ? empty : t(empty)} />}
      </span>
    </>
  )
}

function Opening({ label, count }: { label: string; count: number }) {
  return (
    <span className="flex flex-col gap-1">
      <SectionLabel className="leading-snug en:lg:min-h-8">{label}</SectionLabel>
      <strong className="font-display text-score-sm leading-none font-semibold">{count}</strong>
    </span>
  )
}

function Line({ label, value, ct }: { label: string; value?: string; ct?: boolean }) {
  return (
    <span className="flex items-baseline justify-between gap-2 text-aux text-text-2">
      <span>{label}</span>
      {value && (
        <span className={cn('shrink-0 font-mono text-label', ct ? 'text-side-ct' : 'text-text')}>{value}</span>
      )}
    </span>
  )
}

function Habits({ player, habit: h }: { player: PlayerCard; habit?: Habit }) {
  const { t } = useTranslation()
  const place = useLabel()
  const { report } = useReport()
  const order = report.advanced.radar?.zones ?? []
  return (
    <Card id="player-detail" className="min-w-0 gap-4.5 p-3.5 md:p-5">
      <div className="flex flex-wrap items-baseline justify-between gap-2">
        <h2 className="font-display text-summary leading-tight font-semibold wrap-anywhere uppercase">{player.name}</h2>
        <SectionLabel>{t('player.match')}</SectionLabel>
      </div>
      {h ? (
        <div className="grid items-start gap-5 md:grid-cols-2 lg:grid-cols-3">
          <Group label={t('player.ct')} note={`${t('map.alive')} ${ratio(h.alive.length, h.ct.length)}`}>
            {sortedZones(h.zones, order).map(([zone, rounds]) => <Stat key={zone} label={place(zone)} rounds={rounds} ct />)}
            <Stat label={t('map.eliminated')} rounds={h.dead} count={!h.ct.length ? '—' : undefined} />
            <Stat label={t('map.ended')} rounds={h.ended} optional />
            <Stat label={t('map.unknownZone')} rounds={h.unlocated} optional />
            <Stat label={t('map.unplaced')} rounds={h.missing} optional />
          </Group>
          <Group label={t('player.loadout')}>
            <Stat
              label={t('player.sniper')}
              rounds={h.sniper}
              count={player.observed ? ratio(h.sniper.length, player.observed) :
                h.equipment_missing.length ? t('map.missing') : '—'}
            />
            <Stat label={t('player.noEquipment')} rounds={h.equipment_missing} optional />
            <Stat label={t('player.deadAt10')} rounds={h.equipment_dead} optional />
            <Stat label={t('player.endedAt10')} rounds={h.equipment_ended} optional />
            <Stat label={t('player.kills')} rounds={h.kills} />
            <Stat label={t('player.deaths')} rounds={h.deaths} />
          </Group>
          <Group label={t('player.utility')} note={t('player.byRound')}>
            {utilityRows(h, player.recorded).map(({ type, rounds, total, missing }) => (
              <Stat
                key={type}
                label={t(`player.types.${type}`)}
                rounds={rounds}
                count={!total && missing ? t('map.missing') : ratio(rounds.length, total)}
                note={missing ? t('player.missingRounds', { count: missing }) : undefined}
              />
            ))}
          </Group>
        </div>
      ) : <p>{t('map.missing')}</p>}
    </Card>
  )
}

function Group({ label, note, children }: { label: string; note?: string; children: ReactNode }) {
  return (
    <section className="flex min-w-0 flex-col gap-3">
      <div className="flex flex-wrap items-baseline justify-between gap-1.5 border-b border-border pb-2.5">
        <h3 className="font-display text-card leading-tight font-semibold">{label}</h3>
        {note && <SectionLabel>{note}</SectionLabel>}
      </div>
      {children}
    </section>
  )
}

type StatProps = { label: string; rounds: number[]; count?: string; note?: string; optional?: boolean; ct?: boolean }

function Stat({ label, rounds, count, note, optional, ct }: StatProps) {
  if (optional && !rounds.length) return null
  return (
    <div className="flex flex-col gap-1.5">
      <div className="flex flex-wrap items-baseline justify-between gap-2">
        <span>{label}</span>
        <strong className={cn('font-display text-num leading-tight font-semibold', ct && 'text-side-ct')}>
          {count ?? rounds.length}
        </strong>
      </div>
      {note && <span className="text-aux text-text-3">{note}</span>}
      <RoundLinks rounds={rounds} source="player" />
    </div>
  )
}
