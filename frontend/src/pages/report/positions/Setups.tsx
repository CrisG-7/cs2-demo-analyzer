import { type ReactNode, useState } from 'react'
import { useTranslation } from 'react-i18next'

import { Button } from '@/components/ui/button'
import { Card } from '@/components/ui/card'
import type { Location, Snapshot } from '@/lib/advanced'
import { exactClock, roundTag } from '@/lib/format'
import { useReport } from '../ReportPage'
import { MapPanel, revealPanel, useMap } from './MapPanel'
import { type MapRound, attackGroups, comparePositions, formations } from './model'
import { type Pin, Pins } from './Pins'
import { Coverage, EntryTime, PanelHeading, Ratio, useLabel, useLocationName, useRouteName } from './shared'

const statusLabel = {
  ended: 'map.ended', missing: 'map.unplaced', incomplete: 'map.unplaced',
  unknown_zone: 'map.unknownZone', all_dead: 'map.allOut',
}

function Evidence({ row: { entry, push } }: { row: MapRound }) {
  const { t } = useTranslation()
  const label = useLabel()
  const routeName = useRouteName()
  return (
    <div className="map-section flex flex-wrap gap-x-4 gap-y-2 text-aux text-text-2">
      <span>
        <b className="text-side-ct">CT</b>　
        {push.events.map((e, index) => (
          <span key={index}>
            {index > 0 && ' / '}{label(e.zone)} {t(`map.${e.kind}`)} · <span className="whitespace-nowrap">{exactClock(e.seconds)}</span>
          </span>
        ))}
        {push.reason === 'missing' ? (push.events.length ? ' / ' : '') + t('map.missing') : !push.events.length && t('map.noPush')}
      </span>
      <span><b className="text-side-t">T</b>　{routeName(entry)}
        {entry.seconds !== null && <> · <EntryTime entry={entry} /> · {t(`map.${entry.pace}`)}</>}
      </span>
    </div>
  )
}

type SetupProps = {
  map: ReturnType<typeof useMap>
  row: MapRound
  frame: Snapshot | null
  children: ReactNode
}

function SetupMap({ map, row, frame, children }: SetupProps) {
  const { t } = useTranslation()
  const locationName = useLocationName(frame)
  const { report, openPlayer } = useReport()
  const { names } = report.advanced
  const status = frame?.status ?? 'missing'
  const pins: Pin[] = []
  const unplaced: ReactNode[] = []

  function add(player: Location, death?: number) {
    const { id, point, floor, xyz } = player
    const name = names[id] ?? t('map.missing')
    const place = locationName(player)
    const time = death === undefined ? '' : exactClock(death)
    const state = time ? t('map.eliminated') : t('map.alive')
    const validFloor = map.radar?.floors.some((f) => f.id === floor)
    if (validFloor && floor !== map.floor) return
    if (map.failed || !point || !xyz || !validFloor) {
      unplaced.push(
        <span className="flex flex-wrap items-center gap-x-2" key={id}>
          {state}
          <button type="button" className="map-link map-ink font-display text-lead font-semibold underline"
            onClick={(e) => openPlayer(id, e.currentTarget)}>{name}</button>
          {time && <span className="font-mono text-label whitespace-nowrap">{time}</span>}
          {place}
        </span>,
      )
    } else {
      pins.push({
        key: id, point, kind: time ? 'dead' : 'alive',
        title: [t('map.goPlayer', { name }), place, state, time].filter(Boolean).join(' · '),
        text: <><span className="line-clamp-2">{name}</span>{time && <span className="font-mono text-label-sm whitespace-nowrap">{time}</span>}</>,
        action: (opener) => openPlayer(id, opener),
      })
    }
  }
  if (status !== 'ended') frame?.alive.forEach((p) => add(p))
  frame?.dead.forEach((p) => add(p, p.seconds))

  return (
    <MapPanel map={map} heading={children}
      legend={<><b className="map-ink">■</b> {t('map.alive')}　<b>×</b> {t('map.location')}</>}
      footer={
        <>
          {status !== 'ok' && (
            <p className="map-note map-section">
              {t(statusLabel[status])}
              {status === 'ended' && <> · <span className="whitespace-nowrap">{exactClock(row.end)}</span></>}
            </p>
          )}
          {frame && frame.sampled !== null && frame.sampled !== frame.target && (
            <p className="map-note map-section">{t('map.sampled')} · <span className="whitespace-nowrap">{exactClock(frame.sampled)}</span></p>
          )}
          {!!unplaced.length && <div className="map-section flex flex-col text-aux text-text-2">{unplaced}</div>}
          <Evidence row={row} />
        </>
      }>
      <Pins pins={pins} />
    </MapPanel>
  )
}

type Selection = { rows: MapRound[]; current: number; choose: (row: MapRound) => void }

function DefenseList({ groups, known, zones, current, choose, rows }: Selection &
  ReturnType<typeof formations> & { zones: string[] }) {
  const { t } = useTranslation()
  return (
    <Card className="map-card">
      <PanelHeading title={t('map.formations')}>
        {!!zones.length && <span className="map-note">{zones.length === 4 ? t('map.nukeOrder') : t('map.order')}</span>}
      </PanelHeading>
      <Coverage known={known} total={rows.length} />
      {groups.map(({ rows: members, count }) => {
        const first = members[0]
        const status = first.setup.CT.status
        const comparison = count.length ? comparePositions(members) : null
        const reason = status === 'ok' ? 'map.unknownZone' : statusLabel[status]
        return (
          <div key={first.round} className="map-section map-group" data-current={members.some((r) => r.round === current)}>
            <div className="map-row">
              <div className="flex flex-wrap items-center gap-2">
                <h3 className="map-title">{count.length ? count.join(' – ') : t(reason)}</h3>
                {!!comparison && <span className="map-note">{t(`map.${comparison}`)}</span>}
              </div>
              {!!count.length && <Ratio count={members.length} total={known} />}
            </div>
            <div className="flex flex-wrap gap-2">
              {members.map((r) => (
                <button key={r.round} type="button" className="map-chip" aria-pressed={current === r.round}
                  onClick={() => choose(r)}>{roundTag(r.round)}</button>
              ))}
            </div>
          </div>
        )
      })}
    </Card>
  )
}

function AttackList({ rows, groups, current, choose }: Selection & { groups: ReturnType<typeof attackGroups> }) {
  const { t } = useTranslation()
  const routeName = useRouteName()
  const known = rows.filter((r) => r.entry.reason !== 'missing').length
  return (
    <Card className="map-card">
      <PanelHeading title={t('map.select')}><span className="map-note">{t('map.routeTime')}</span></PanelHeading>
      <Coverage known={known} total={rows.length} />
      {groups.map(({ key, rows: members }) => (
        <div className="map-section map-group" key={key} data-current={members.some((r) => r.round === current)}>
          <div className="map-row">
            <h3 className="font-semibold">{t(`map.${key}`)}</h3>
            {key !== 'missing' && <Ratio count={members.length} total={known} />}
          </div>
          <div className="map-entry-grid">
            {members.map((r) => (
              <button type="button" key={r.round} aria-pressed={r.round === current}
                onClick={() => choose(r)} className="map-chip" data-long={r.entry.seconds !== null && r.entry.path?.steps.length !== 1}>
                <span>{roundTag(r.round)}</span>
                <span className="min-w-0 font-sans">{r.entry.seconds !== null && routeName(r.entry)}</span>
                <EntryTime entry={r.entry} stacked />
              </button>
            ))}
          </div>
        </div>
      ))}
    </Card>
  )
}

export function Setups({ rows }: { rows: MapRound[] }) {
  const { t } = useTranslation()
  const { filters: { side }, openRound } = useReport()
  const map = useMap()
  const zones = map.radar?.zones ?? []
  const defense = side === 'CT'
  const ct = defense ? formations(rows, zones) : null
  const attack = defense ? [] : attackGroups(rows)
  const groups = ct?.groups ?? attack
  const [picked, setPicked] = useState<number>()
  const [atEntry, setAtEntry] = useState(false)
  const row = rows.find((r) => r.round === picked) ?? groups[0].rows[0]
  const { round, entry, setup } = row
  const frame = atEntry ? entry.snapshot : setup[side]

  function changeTime(next: boolean) {
    setAtEntry(next)
    map.setHidden(false)
  }

  function choose(next: MapRound) {
    setPicked(next.round)
    changeTime(atEntry && next.entry.seconds !== null)
    requestAnimationFrame(() => revealPanel(map.ref.current, true))
  }

  return (
    <>
      <SetupMap map={map} row={row} frame={frame}>
        <div className="flex flex-wrap items-center gap-2">
          <strong className="map-ink font-display text-section whitespace-nowrap" aria-live="polite">{roundTag(round)}</strong>
          {defense ? <span className="font-mono text-lead whitespace-nowrap">{exactClock(20)}</span> : (
            <div className="map-segment" role="group" aria-label={t('map.moment')}>
              <Button variant="segment" aria-pressed={!atEntry} onClick={() => changeTime(false)}>{t('map.sec20')}</Button>
              <Button variant="segment" aria-pressed={atEntry} disabled={entry.seconds === null}
                onClick={() => changeTime(true)}>{t('map.entry')}</Button>
            </div>
          )}
          {atEntry && <span className="text-aux"><EntryTime entry={entry} /></span>}
        </div>
        <Button variant="primary" className="map-action gap-2" onClick={(e) =>
          openRound(round, e.currentTarget, defense ? 'ct' : atEntry ? 'entry' : 't20')}>
          {t('map.details')} <span aria-hidden="true">↗</span>
        </Button>
      </SetupMap>
      {ct ? <DefenseList rows={rows} {...ct} zones={zones} current={round} choose={choose} />
        : <AttackList rows={rows} groups={attack} current={round} choose={choose} />}
    </>
  )
}
