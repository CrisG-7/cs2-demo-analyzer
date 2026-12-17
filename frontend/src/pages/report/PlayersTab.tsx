import { useLayoutEffect, useRef } from 'react'
import { useTranslation } from 'react-i18next'
import { useLocation } from 'react-router'

import { GameIcon } from '@/components/ui/game-icon'
import type { Habit, PlayerCard, Utility } from '@/lib/advanced'
import { roundTag } from '@/lib/format'
import { useIsPhone } from '@/lib/useIsPhone'
import { cn } from '@/lib/utils'

import { Panel, PanelTitle } from './Panel'
import { emptyVisits, utilityCountLabel, utilityRows } from './playerRows'
import { usePlaceName } from './positions/shared'
import { useReport } from './ReportPage'
import { RoundLinks } from './RoundButton'

export function PlayersTab() {
  const { t } = useTranslation()
  const { report, playerId, selectPlayer } = useReport()
  const { players, advanced } = report
  const phone = useIsPhone()
  const { state, key } = useLocation()
  const details = useRef<HTMLDivElement>(null)
  const selected = players.find((p) => p.id === playerId)

  function reveal() {
    details.current?.focus({ preventScroll: true })
    details.current?.scrollIntoView({ block: 'start' })
  }

  useLayoutEffect(() => {
    if (state?.fromMap) reveal()
  }, [key, state])

  if (advanced.unavailable || !selected) return <p className="text-text-2">{t('player.missing')}</p>
  return (
    <section aria-label={t('report.players')} className="flex min-w-0 flex-col gap-5">
      <div className="grid grid-cols-1 gap-3 md:grid-cols-2 lg:grid-cols-5">
        {players.map((player) => {
          const active = player.id === playerId
          return (
            <button
              key={player.id}
              type="button"
              aria-pressed={active}
              aria-controls="player-detail"
              title={player.name}
              className={cn(
                'grid min-w-0 cursor-pointer gap-2.5 border border-t-3 p-3.5 text-left wrap-anywhere',
                'hover:border-brand hover:bg-raised motion-safe:transition-colors motion-safe:duration-150',
                'md:row-span-5 md:grid-rows-subgrid lg:px-3 xl:px-4',
                active ? 'border-brand bg-raised' : 'border-border bg-panel',
              )}
              onClick={() => {
                selectPlayer(player.id)
                if (phone) requestAnimationFrame(reveal)
              }}
            >
              <PlayerSummary player={player} />
            </button>
          )
        })}
      </div>
      <div
        id="player-detail"
        ref={details}
        tabIndex={-1}
        className="grid scroll-mt-4 items-start gap-5 lg:grid-cols-[minmax(0,1fr)_minmax(0,1.7fr)]"
      >
        <PlayerDetails key={selected.id} player={selected} habit={advanced.habits[selected.id]} />
      </div>
      <p className="text-aux text-text-3">
        {t('player.visits')} {players.some((p) => p.a == null) && t('player.noAssists')}
      </p>
    </section>
  )
}

function PlayerSummary({ player }: { player: PlayerCard }) {
  const { t } = useTranslation()
  const placeName = usePlaceName()
  const { report } = useReport()
  const habit = report.advanced.habits[player.id]
  const stats = [
    ['player.kills', player.kills],
    ['player.deaths', player.deaths],
    ['player.sniper', player.sniper_kills],
  ] as const
  return (
    <>
      <strong className="font-display text-card leading-tight font-semibold uppercase">{player.name}</strong>
      <span className="flex flex-wrap items-center justify-between gap-1.5">
        <span className="font-mono text-label text-text-3">K / D / A</span>
        <span className="font-display text-num leading-tight font-semibold">
          {player.k ?? t('map.missing')} / {player.d ?? t('map.missing')} / {player.a ?? '—'}
        </span>
      </span>
      <span className="grid grid-cols-[1fr_1fr_1.35fr] gap-1 border-y border-border-strong py-2.5">
        {stats.map(([id, value]) => (
          <span key={id} className="flex flex-col justify-between gap-1">
            <span className="text-label leading-tight text-text-2">{t(id)}</span>
            <strong className={value == null ? 'text-label text-text-3' : 'font-display text-num leading-tight font-semibold'}>
              {value ?? t('map.missing')}
            </strong>
          </span>
        ))}
      </span>
      {(['CT', 'T'] as const).map((side) => {
        const places = player.visits[side]
        const empty = emptyVisits(habit, side)
        return (
          <span key={side} className="grid grid-cols-[1.5rem_minmax(0,1fr)] items-start gap-1.5 text-aux">
            <strong className={cn('font-display text-lead leading-tight', side === 'CT' ? 'text-side-ct' : 'text-side-t')}>{side}</strong>
            <span>{places.length ? places.map((p) => placeName(p, places)).join(' / ') : empty === '—' ? empty : t(empty)}</span>
          </span>
        )
      })}
    </>
  )
}

const utilityIcons: Record<Utility, string[]> = {
  smoke: ['smokegrenade'],
  flash: ['flashbang'],
  fire: ['molotov', 'incgrenade'],
  he: ['hegrenade'],
}

function PlayerDetails({ player, habit }: { player: PlayerCard; habit?: Habit }) {
  const { t } = useTranslation()
  const { report } = useReport()
  const { evidence } = report.advanced
  if (!habit) return <p className="text-text-2">{t('player.missing')}</p>

  function label(round: number, type: Utility) {
    const count = utilityCountLabel(evidence[round]?.players[player.id], type, t)
    return [roundTag(round), count].filter(Boolean).join(' ')
  }

  return (
    <>
      <Panel>
        <PanelTitle><span className="uppercase">{player.name}</span></PanelTitle>
        {(['kills', 'deaths'] as const).map((key) => (
          <div key={key} className="grid gap-2 border-b border-border p-4 last:border-b-0">
            <h3 className="flex items-center justify-between gap-2">
              <strong>{t(`player.${key}`)}</strong>
              <span className="font-mono text-label text-text-3">
                {player[key] === null ? t('map.missing') : t('map.rounds', { count: player[key] })}
              </span>
            </h3>
            <RoundLinks rounds={habit[key].toSorted((a, b) => a - b)} source="player" />
          </div>
        ))}
      </Panel>
      <Panel>
        <PanelTitle note={t('player.used')}>{t('player.utility')}</PanelTitle>
        {utilityRows(habit, player.recorded).map(({ type, total, rounds, missing }) => (
          <div key={type} className="grid gap-3 border-b border-border p-4 last:border-b-0 md:grid-cols-[136px_minmax(0,1fr)]">
            <div className="flex items-start gap-2">
              <span className="flex w-9 items-center justify-center gap-0.5">
                {utilityIcons[type].map((asset) => (
                  <GameIcon key={asset} asset={asset} label={t(`gear.${asset}`)} className="h-6 w-4" />
                ))}
              </span>
              <div>
                <h3 className="font-semibold">{t(`player.types.${type}`)}</h3>
                <span className="font-mono text-label text-text-3">
                  {total > 0 && (missing.length ? `${rounds.length} / ${total}` : t('map.rounds', { count: rounds.length }))}
                  {total === 0 && (missing.length ? `${t('map.known')} 0` : '—')}
                </span>
              </div>
            </div>
            <div className="flex min-w-0 flex-col gap-2">
              <RoundLinks rounds={rounds} source="player" label={(n) => label(n, type)} />
              {!!missing.length && (
                <div className="flex flex-wrap items-center gap-1.5 text-aux text-text-3">
                  <span>{t('player.missingRounds', { count: missing.length })}</span>
                  {/* 记录不完整的回合仅作标注，不作为确认使用的依据。 */}
                  {missing.map((n) => <span key={n} className="font-mono text-label">{roundTag(n)}</span>)}
                </div>
              )}
            </div>
          </div>
        ))}
      </Panel>
    </>
  )
}
