import { useEffect, useLayoutEffect, useRef, useState } from 'react'
import { useTranslation } from 'react-i18next'
import { useLocation } from 'react-router'

import { Button } from '@/components/ui/button'
import { GameIcon } from '@/components/ui/game-icon'
import type { Habit, PlayerCard, Utility } from '@/lib/advanced'
import { roundTag } from '@/lib/format'
import { useIsPhone } from '@/lib/useIsPhone'
import { cn } from '@/lib/utils'

import { Panel, PanelTitle } from './Panel'
import { utilityCountLabel, utilityRows } from './playerRows'
import { HeatTab } from './heat/HeatTab'
import { useHeatText } from './heat/text'
import { ReportHint } from './ReportHint'
import { useReport } from './ReportPage'
import { RoundLinks } from './RoundButton'

export function PlayersTab() {
  const { t } = useTranslation()
  const { report, playerId, selectPlayer, active, heat, setHeat } = useReport()
  const [visited, setVisited] = useState(heat)
  const l = useHeatText()
  const tabs = useRef<HTMLDivElement>(null)
  useEffect(() => {
    if (heat) setVisited(true)
  }, [heat])

  function showHeat() {
    setHeat(true)
    requestAnimationFrame(() => {
      tabs.current?.querySelector<HTMLButtonElement>('button[aria-pressed="true"]')?.focus({ preventScroll: true })
      tabs.current?.scrollIntoView({ block: 'start' })
    })
  }
  const { players, advanced } = report
  const phone = useIsPhone()
  const { state } = useLocation()
  const details = useRef<HTMLDivElement>(null)
  const selected = players.find((p) => p.id === playerId)

  function reveal() {
    details.current?.focus({ preventScroll: true })
    details.current?.scrollIntoView({ block: 'start' })
  }

  useLayoutEffect(() => {
    if (active && !heat && state?.fromMap) reveal()
  }, [])

  if (advanced.unavailable || !selected) return <p className="text-text-2">{t('player.missing')}</p>
  return (
    <section aria-label={t('report.players')} className="flex min-w-0 flex-col gap-5">
      {heat ? <ReportHint key="heat" name="heat" text={l.heatHint} help={l.heatHelp} />
        : <ReportHint key="players" name="players" text={l.dataHint} help={l.dataHelp} />}
      <div className="flex flex-wrap items-center justify-between gap-2 scroll-mt-4" ref={tabs}>
        <div role="group" aria-label={t('report.players')} className="map-segment players-tabs">
          <Button variant="segment" className="min-h-11" aria-pressed={!heat}
            onClick={() => setHeat(false)}>{l.data}</Button>
          <Button variant="segment" className="min-h-11" aria-pressed={heat}
            onClick={() => setHeat(true)}>{l.heat}</Button>
        </div>
        <span className="font-mono text-aux wrap-anywhere">{selected.name}</span>
      </div>
      {(heat || visited) && <div className={heat ? 'contents' : 'hidden'}><HeatTab /></div>}
      {!heat && (
        <>
          <div className="grid grid-cols-1 gap-3 md:grid-cols-2 lg:grid-cols-5">
            {players.map((player) => {
              const picked = player.id === playerId
              return (
                <button
                  key={player.id}
                  type="button"
                  aria-pressed={picked}
                  aria-controls={active ? "player-detail" : undefined}
                  title={player.name}
                  className={cn(
                    'grid min-w-0 cursor-pointer gap-2.5 border border-t-3 p-3.5 text-left wrap-anywhere',
                    'hover:border-brand hover:bg-raised motion-safe:transition-colors motion-safe:duration-150',
                    'md:row-span-3 md:grid-rows-subgrid lg:px-3 xl:px-4',
                    picked ? 'border-brand bg-raised' : 'border-border bg-panel',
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
            id={active ? "player-detail" : undefined}
            ref={details}
            tabIndex={-1}
            className="grid scroll-mt-4 items-start gap-5 lg:grid-cols-[minmax(0,1fr)_minmax(0,1.7fr)]"
          >
            <PlayerDetails key={selected.id} player={selected} habit={advanced.habits[selected.id]} showHeat={showHeat} />
          </div>
          {players.some((p) => p.a == null) && <p className="text-aux text-text-3">{t('player.noAssists')}</p>}
        </>
      )}
    </section>
  )
}

function PlayerSummary({ player }: { player: PlayerCard }) {
  const { t } = useTranslation()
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
    </>
  )
}

const utilityIcons: Record<Utility, string[]> = {
  smoke: ['smokegrenade'],
  flash: ['flashbang'],
  fire: ['molotov', 'incgrenade'],
  he: ['hegrenade'],
}

function PlayerDetails({ player, habit, showHeat }: { player: PlayerCard; habit?: Habit; showHeat: () => void }) {
  const l = useHeatText()
  const { t } = useTranslation()
  const { report, openThrows } = useReport()
  const { evidence } = report.advanced
  if (!habit) return <p className="text-text-2">{t('player.missing')}</p>

  function label(round: number, type: Utility) {
    const count = utilityCountLabel(evidence[round]?.players[player.id], type, t)
    return [roundTag(round), count].filter(Boolean).join(' ')
  }

  return (
    <>
      <Panel>
        <PanelTitle note={
          <button className="report-link" type="button" onClick={showHeat}>{l.heat} ↗</button>
        }>{player.name}</PanelTitle>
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
        <PanelTitle note={
          <button className="report-link" type="button"
            onClick={(e) => openThrows(player.id, e.currentTarget)}>{l.throws} ↗</button>
        }>{t('player.utility')} <span className="font-sans text-label font-normal text-text-3">{t('player.used')}</span></PanelTitle>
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
