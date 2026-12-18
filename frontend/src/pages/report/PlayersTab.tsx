import { useEffect, useLayoutEffect, useRef, useState } from 'react'
import { useTranslation } from 'react-i18next'
import { useLocation } from 'react-router'

import { Button } from '@/components/ui/button'
import { GameIcon } from '@/components/ui/game-icon'
import type { Habit, PlayerCard, Utility } from '@/lib/advanced'
import { roundTag } from '@/lib/format'

import { Panel } from './Panel'
import { utilityCountLabel, utilityRows } from './playerRows'
import { HeatTab } from './heat/HeatTab'
import { useHeatText } from './heat/text'
import { ReportHint } from './ReportHint'
import { useReport } from './ReportPage'
import { RoundLinks } from './RoundButton'
import './players.css'

export function PlayersTab() {
  const { t } = useTranslation()
  const { report, focusName, playerId, selectPlayer, active, heat, setHeat } = useReport()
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
    <section aria-label={t('report.players')} className="players-view">
      {heat ? <ReportHint key="heat" name="heat" text={l.heatHint} help={l.heatHelp} />
        : <ReportHint key="players" name="players" text={l.dataHint} help={l.dataHelp} />}
      <div className="players-nav" ref={tabs}>
        <div role="group" aria-label={t('report.players')} className="players-tabs">
          <Button variant="segment" className="min-h-11" aria-pressed={!heat}
            onClick={() => setHeat(false)}>{l.data}</Button>
          <Button variant="segment" className="min-h-11" aria-pressed={heat}
            onClick={() => setHeat(true)}>{l.heat}</Button>
        </div>
        <span className="players-current">{selected.name}</span>
      </div>
      {(heat || visited) && <div className={heat ? 'contents' : 'hidden'}><HeatTab /></div>}
      {!heat && (
        <div className="players-grid">
          <Panel className="players-list">
            <header className="players-heading">
              <h2>{focusName}</h2>
              <span className="players-kda">K / D / A</span>
            </header>
            {players.map((player) => (
              <button
                key={player.id}
                type="button"
                aria-pressed={player.id === playerId}
                aria-controls={active ? 'player-detail' : undefined}
                title={player.name}
                className="players-row"
                onClick={() => {
                  selectPlayer(player.id)
                  if (window.matchMedia('(width < 736px)').matches) requestAnimationFrame(reveal)
                }}
              >
                <span className="players-line">
                  <strong>{player.name}</strong>
                  <span className="players-kda"><RecordValue player={player} /></span>
                </span>
                <span className="players-summary">
                  <Metrics player={player} />
                </span>
              </button>
            ))}
            {players.some((p) => p.a == null) && <p className="p-3 text-aux text-text-3">{t('player.noAssists')}</p>}
          </Panel>
          <div id={active ? 'player-detail' : undefined} ref={details} tabIndex={-1} className="players-detail">
            <PlayerDetails key={selected.id} player={selected} habit={advanced.habits[selected.id]} showHeat={showHeat} />
          </div>
        </div>
      )}
    </section>
  )
}

function RecordValue({ player }: { player: PlayerCard }) {
  const { t } = useTranslation()
  return <>{player.k ?? t('map.missing')} / {player.d ?? t('map.missing')} / {player.a ?? '—'}</>
}

function Metrics({ player }: { player: PlayerCard }) {
  const l = useHeatText()
  const { t } = useTranslation()
  return (
    <>
      <span>{l.openings.kills} <b>{player.kills ?? t('map.missing')}</b></span>
      <span>{l.openings.deaths} <b>{player.deaths ?? t('map.missing')}</b></span>
      <span>{t('player.sniper')} <b>{player.sniper_kills ?? t('map.missing')}</b></span>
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
    <Panel className="players-info">
      <header className="players-heading">
        <h2 className="players-name">{player.name}</h2>
        <Button variant="secondary" onClick={showHeat}>{l.heat}　↗</Button>
      </header>
      <div className="players-metrics">
        <span>K / D / A <b><RecordValue player={player} /></b></span>
        <Metrics player={player} />
      </div>
      {(['kills', 'deaths'] as const).map((key) => (
        <div key={key} className="players-section">
          <h3>{l.openings[key]} <span className="players-total">{player[key] ?? t('map.missing')}</span></h3>
          <RoundLinks rounds={habit[key].toSorted((a, b) => a - b)} source="player" />
        </div>
      ))}
      <header className="players-heading players-utility">
        <h2>{l.usedTitle}</h2>
        <Button variant="primary" onClick={(e) => openThrows(player.id, e.currentTarget)}>{l.throws} ↗</Button>
      </header>
      {utilityRows(habit, player.recorded).map(({ type, total, rounds, missing }) => (
        <div key={type} className="players-section">
          <div className="players-line">
            <h3>
              {utilityIcons[type].map((asset) => (
                <GameIcon key={asset} asset={asset} label={t(`gear.${asset}`)} className="h-[23px] w-[15px]" />
              ))}
              {l.utility[type]}
            </h3>
            <span className="players-kda" title={t('player.used')}>
              {total > 0 ? `${rounds.length} / ${total}` : missing.length ? `${t('map.known')} 0` : '—'}
            </span>
          </div>
          <RoundLinks rounds={rounds} source="player" label={(n) => label(n, type)} />
          {!!missing.length && (
            <div className="flex flex-wrap items-center gap-1.5 text-aux text-text-3">
              <span>{t('player.missingRounds', { count: missing.length })}</span>
              {missing.map((n) => <span key={n} className="font-mono text-label">{roundTag(n)}</span>)}
            </div>
          )}
        </div>
      ))}
    </Panel>
  )
}
