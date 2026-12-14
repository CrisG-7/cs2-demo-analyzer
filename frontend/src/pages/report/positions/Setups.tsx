import { type ReactNode, useState } from 'react'
import { useTranslation } from 'react-i18next'

import { Button } from '@/components/ui/button'
import { Card } from '@/components/ui/card'
import type { Location, Snapshot } from '@/lib/advanced'
import { exactClock, roundTag } from '@/lib/format'
import { useReport } from '../ReportPage'
import { RoundButton, RoundLinks } from '../RoundButton'
import { MapPanel, useMap } from './MapPanel'
import { type MapRound, complete, destination, formations, initialAttack, numbers, percent } from './model'
import { type Pin, Pins } from './Pins'
import { Coverage, useLabel, useRouteName } from './shared'

const statusLabel = {
  ended: 'map.ended', missing: 'map.unplaced', incomplete: 'map.unplaced',
  unknown_zone: 'map.unknownZone', all_dead: 'map.allOut',
}

type SetupProps = {
  map: ReturnType<typeof useMap>
  row: MapRound
  frame: Snapshot | null
  heading: ReactNode
  meta?: ReactNode
  entry?: boolean
  children?: ReactNode
}

function SetupMap({ map, row, frame, heading, meta, entry, children }: SetupProps) {
  const { t } = useTranslation()
  const label = useLabel()
  const { report, openPlayer } = useReport()
  const { names } = report.advanced
  const status = frame?.status ?? 'missing'
  const pins: Pin[] = []
  const unplaced: ReactNode[] = []

  function add(player: Location, death?: number) {
    const { id, point, floor, area, zone } = player
    const name = names[id]
    const place = area || zone
    const time = death === undefined ? '' : exactClock(death)
    if ((entry && time) || map.failed || !point || !map.radar?.floors.some((f) => f.id === floor)) {
      unplaced.push(
        <span className="flex flex-wrap items-center gap-1" key={id}>
          {time ? t('map.eliminated') : t('map.alive')}
          <button type="button" className="map-ink cursor-pointer font-display text-lead font-semibold uppercase underline"
            onClick={() => openPlayer(id)}>{name}</button>
          {time && <span className="font-mono text-label">{time}</span>}
          {place && label(place)}
          {floor && label(floor)}
        </span>,
      )
    } else if (floor === map.floor) {
      pins.push({
        key: id, point, kind: time ? 'dead' : 'alive',
        title: [t('map.goPlayer', { name }), time ? t('map.eliminated') : t('map.alive'), time].join(' '),
        text: <><span>{name}</span>{time && <span className="font-mono text-label-sm">{time}</span>}</>,
        action: () => openPlayer(id),
      })
    }
  }
  frame?.alive.forEach((p) => add(p))
  frame?.dead.forEach((p) => add(p, p.seconds))

  return (
    <MapPanel map={map} heading={heading} meta={meta}
      legend={<><b className="map-ink">■</b> {t('map.alive')}
        {!entry && <>　<b className="map-ink">×</b> {t('map.location')}</>}</>}
      footer={
        <>
          {status !== 'ok' && (
            <p className="text-aux text-text-2">
              {t(statusLabel[status])}
              {frame?.status === 'ended' && ' · ' + exactClock(row.end)}
            </p>
          )}
          {frame && frame.sampled !== null && frame.sampled !== frame.target && (
            <p className="text-aux text-text-2">{t('map.sampled')} · {exactClock(frame.sampled)}</p>
          )}
          {children}
          {children && !entry && !map.failed && !!frame?.dead.some((p) => p.point && p.floor === map.floor) && (
            <p className="text-aux text-text-2">
              {t('map.eliminated')} · {frame.dead.filter((p) => p.point && p.floor === map.floor)
                .map((p) => names[p.id] + ' ' + exactClock(p.seconds)).join(' / ')}
            </p>
          )}
          {!!unplaced.length && <div className="flex flex-col gap-1 text-aux text-text-2">{unplaced}</div>}
        </>
      }>
      <Pins pins={pins} />
    </MapPanel>
  )
}

export function DefenseSetup({ rows }: { rows: MapRound[] }) {
  const { t } = useTranslation()
  const map = useMap()
  const label = useLabel()
  const zones = map.radar?.zones ?? []
  const groups = formations(rows, zones)
  const [index, setIndex] = useState(0)
  const current = groups[index]
  const example = current.rounds[0]
  return (
    <>
      <SetupMap map={map} row={example} frame={example.setup.CT} heading={t('map.ctAt20')}
        meta={
          <>
            {complete(example.setup.CT) && t('map.representative') + ' '}{roundTag(example.round)}
            {complete(example.setup.CT) && ' · ' + current.rounds.length + ' / ' + rows.length}
          </>
        } />
      <Card className="map-card">
        <div className="map-row">
          <h2 className="map-title">{t('map.ctSetup')}</h2>
          <span className="map-note">{t('map.sec20')}</span>
        </div>
        <Coverage known={rows.filter((r) => complete(r.setup.CT)).length} total={rows.length} />
        {groups.map(({ rounds, count }, i) => {
          const first = rounds[0]
          const status = first.setup.CT.status
          const title = status === 'ok'
            ? zones.map((zone, j) => t('map.setupLine', { zone: label(zone), count: count[j] })).join(' / ')
            : t(statusLabel[status]) + ' · ' + roundTag(first.round)
          return (
            <div key={first.round} className="flex flex-col gap-1">
              <div className="flex items-center justify-between gap-2">
                <button type="button" className="min-h-9 cursor-pointer text-left underline decoration-border-strong underline-offset-4 hover:text-accent-text aria-pressed:text-accent-text"
                  aria-pressed={index === i} onClick={() => { setIndex(i); map.reveal() }}>{title}</button>
                <span className="flex items-center gap-1">
                  <span className="font-mono text-label text-text-2">{percent(rounds.length, rows.length)}</span>
                  <strong className="map-count map-ink">×{rounds.length}</strong>
                </span>
              </div>
              <RoundLinks rounds={numbers(rounds)} source="ct" />
            </div>
          )
        })}
      </Card>
    </>
  )
}

export function AttackSetup({ rows }: { rows: MapRound[] }) {
  const { t } = useTranslation()
  const { focusName, openRound } = useReport()
  const map = useMap()
  const routeName = useRouteName()
  const [current, choose] = useState(() => initialAttack(rows))
  const [atEntry, changeTime] = useState(false)
  const { round, setup, entry } = current
  const frame = atEntry ? entry.snapshot : setup.T
  const entered = entry.seconds !== null
  const entryTime = entry.seconds === null ? '—' : exactClock(entry.seconds)
  const showCount = frame && frame.status !== 'ended' && frame.status !== 'missing' && frame.status !== 'incomplete'
  function select(next: MapRound) {
    choose(next)
    changeTime(atEntry && next.entry.seconds !== null)
    map.reveal()
  }
  return (
    <>
      <SetupMap map={map} row={current} frame={frame} entry={atEntry} heading={
        <div className="flex flex-wrap items-center gap-2">
          <RoundButton round={round} className="min-h-9"
            onOpen={(n, opener) => openRound(n, opener, atEntry ? 'entry' : 't20')} />
          <div className="map-segment" role="group" aria-label={t('map.moment')}>
            <Button variant="segment" aria-pressed={!atEntry} onClick={() => changeTime(false)}>{t('map.sec20')}</Button>
            <Button variant="segment" aria-pressed={atEntry} disabled={!entered}
              onClick={() => changeTime(true)}>
              {entered ? t('map.entry') : t(`map.${entry.reason}`)}
            </Button>
          </div>
        </div>
      } meta={<>
        {atEntry ? entryTime : exactClock(20)}
        {showCount && <> · {frame.alive.length} / {frame.total} {t('map.alive')}</>}
      </>}>
        <div className="map-row border-t border-border pt-3">
          <strong className="map-ink font-display text-name font-semibold">{routeName(entry)}</strong>
          <span className="text-aux text-text-2">
            {entered ? <>{t(`map.${entry.pace}`)} · {t('map.entry')} {entryTime}</> : t('map.only20')}
          </span>
        </div>
      </SetupMap>
      <Card className="map-card">
        <div className="map-row">
          <h2 className="map-title">{t('map.select')}</h2>
          <span className="map-note">{focusName} · T</span>
        </div>
        <Coverage known={rows.filter((r) => r.entry.reason !== 'missing').length} total={rows.length} />
        {['toA', 'toB', 'no_entry', 'unknownSite', 'missing'].map((group) => {
          const members = rows.filter((r) => destination(r.entry) === group)
          if (!members.length) return null
          return (
            <div className="flex flex-col gap-1" key={group}>
              <div className="map-row">
                <h3>{t(`map.${group}`)}</h3>
                <span className="font-mono text-label text-text-2">
                  {members.length} / {rows.length} · {percent(members.length, rows.length)}
                </span>
              </div>
              {members.map((r) => (
                <button type="button" key={r.round} aria-pressed={r.round === round} onClick={() => select(r)}
                  className="map-option grid-cols-[auto_1fr_auto]">
                  <span className="font-mono text-aux">{roundTag(r.round)}</span>
                  <span>{routeName(r.entry, true)}</span>
                  <span className="font-mono text-aux text-text-2">{r.entry.seconds === null ? '—' : exactClock(r.entry.seconds)}</span>
                </button>
              ))}
            </div>
          )
        })}
      </Card>
    </>
  )
}
