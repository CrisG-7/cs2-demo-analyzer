import { useRef, useState } from 'react'
import { useTranslation } from 'react-i18next'

import { Button } from '@/components/ui/button'
import { Card } from '@/components/ui/card'
import type { Radar } from '@/lib/advanced'
import { exactClock, roundTag } from '@/lib/format'
import { useReport } from '../ReportPage'
import { RoundLinks } from '../RoundButton'
import { MapPanel, useMap } from './MapPanel'
import { type MapRound, destination, numbers, percent } from './model'
import { type Pin, Pins } from './Pins'
import { Coverage, PacePanel, useLabel, useRouteName } from './shared'

type Route = Radar['routes'][number] & { rows: MapRound[] }
type RouteProps = { routes: Route[]; selected?: Route; pick: (route: Route) => void }

function Arrows({ routes, selected, pick, floor }: RouteProps & { floor?: string }) {
  const label = useLabel()
  const fullName = useRouteName()
  const pins: Pin[] = []
  return (
    <>
      <svg viewBox="0 0 1024 1024" className="map-layer" aria-hidden="true">
        {routes.map((route) => {
          const segment = route.segments.find((s) => s.floor === floor)
          if (!segment) return null
          const { line } = segment
          const [x, y] = line[line.length - 1]
          const [prevX, prevY] = line[line.length - 2]
          const angle = Math.atan2(y - prevY, x - prevX) * 180 / Math.PI
          const active = selected === route
          const muted = !!selected && !active
          const width = active ? 11 : 7
          const floors = route.segments.length > 1 ? route.segments.map((s) => label(s.floor)).join(' → ') : ''
          const count = '×' + route.rows.length
          const action = () => pick(route)
          pins.push({
            key: route.id, kind: 'route', point: line[0], action, selected: active, muted,
            title: [fullName(route.rows[0].entry), count, floors].filter(Boolean).join(' · '),
            text: <>
              <span>{label(route.id)}</span>
              <strong className="font-display text-name">{count}</strong>
              {floors && <span className="w-full text-label-sm">{floors}</span>}
            </>,
          })
          return (
            <g key={route.id} opacity={muted ? 0.38 : 1} onClick={action} className="cursor-pointer"
              strokeLinejoin="round" fill="none">
              <polyline points={line.join(' ')} stroke="var(--bg)" strokeWidth={width + 6} />
              <polyline points={line.join(' ')} stroke="var(--t)" strokeWidth={width} />
              <polyline points={line.join(' ')} stroke="transparent" vectorEffect="non-scaling-stroke" strokeWidth={18} />
              <path data-landmark="" transform={`translate(${x}, ${y}) rotate(${angle})`} d="M4 0 L-26 -16 L-26 16 Z"
                fill="var(--t)" stroke="var(--bg)" strokeWidth={2} />
            </g>
          )
        })}
      </svg>
      <Pins pins={pins} />
    </>
  )
}

function Distribution({ routes, pick, rows }: RouteProps & { rows: MapRound[] }) {
  const { t } = useTranslation()
  const routeName = useRouteName()
  const known = rows.filter((r) => r.entry.reason !== 'missing')
  const entries = known.filter((r) => r.entry.seconds !== null)
  const unknown = entries.filter((r) => !r.entry.route && r.entry.site)
  const sites = ['toA', 'toB', 'no_entry', 'unknownSite'].map((key) => ({
    key, members: rows.filter((r) => destination(r.entry) === key),
  }))
  return (
    <>
      <div className="map-row">
        <h2 className="map-title">{t('map.distribution')}</h2>
        <span className="map-note">{t('map.entryRate')} {percent(entries.length, known.length)}</span>
      </div>
      <Coverage known={known.length} total={rows.length} />
      <div className="map-row">
        {sites.map(({ key, members }) => key === 'unknownSite' && !members.length ? null : (
          <span key={key} className="text-text-2">
            {t(`map.${key}`)} <strong className="map-count text-text">{known.length ? members.length : '—'}</strong>
          </span>
        ))}
      </div>
      <div aria-hidden="true" className="flex h-1 bg-border-strong">
        {sites.slice(0, 2).map(({ key, members }, i) => (
          <span className="map-bar" key={key} style={{
            width: members.length * 100 / rows.length + '%', opacity: i ? 0.56 : 1,
          }} />
        ))}
      </div>
      {!!routes.length && (
        <div className="flex flex-col gap-1">
          {routes.map((route) => (
            <button key={route.id} type="button" className="map-option grid-cols-[1fr_auto_1rem]" onClick={() => pick(route)}>
              <span>{routeName(route.rows[0].entry)}</span>
              <strong className="map-count map-ink">×{route.rows.length}</strong>
              <span className="map-chevron" aria-hidden="true" />
            </button>
          ))}
        </div>
      )}
      {!!unknown.length && (
        <div className="flex flex-col gap-1">
          <span>{t('map.unknownRoute')} ×{unknown.length}</span>
          <RoundLinks rounds={numbers(unknown)} source="entry" />
        </div>
      )}
      {!!sites[3].members.length && <RoundLinks rounds={numbers(sites[3].members)} source="entry" />}
    </>
  )
}

function RouteRounds({ route, clear }: { route: Route; clear: () => void }) {
  const { t } = useTranslation()
  const { focus, opponent, openRound } = useReport()
  const routeName = useRouteName()
  const wins = route.rows.filter((r) => r.winner === focus).length
  const losses = route.rows.filter((r) => r.winner === opponent).length
  const ties = route.rows.length - wins - losses
  const [current, setCurrent] = useState<number>()
  return (
    <>
      <div className="map-row">
        <h2 className="map-title map-ink">{routeName(route.rows[0].entry)}</h2>
        <Button variant="secondary" className="map-action" onClick={clear}>{t('map.routes')}</Button>
      </div>
      <div className="map-row border-b border-border pb-2 text-aux text-text-2">
        <span>{t('map.rounds', { count: route.rows.length })}</span>
        <span className="font-mono">
          {t('map.record', { wins, losses })}
          {!!ties && ' · ' + t('map.ties', { count: ties })}
        </span>
      </div>
      <div className="flex flex-col gap-1">
        <div className="map-run map-note border-l-2 border-transparent pb-1">
          <span>{t('map.round')}</span><span>{t('map.time')}</span>
          <span>{t('map.speed')}</span><span>{t('map.result')}</span>
        </div>
        {route.rows.map(({ round, winner, entry }) => (
          <button type="button" className="map-option map-run text-aux" key={round}
            aria-current={current === round} onClick={(event) => {
              setCurrent(round)
              openRound(round, event.currentTarget, 'entry')
            }}>
            <span className="font-mono">{roundTag(round)}</span>
            <span className="font-mono">{entry.seconds === null ? '—' : exactClock(entry.seconds)}</span>
            <span className="text-text-2">{t(`map.${entry.pace}`)}</span>
            <span>{winner ? t(winner === focus ? 'map.win' : 'map.loss') : '—'}</span>
            <span className="map-chevron" aria-hidden="true" />
          </button>
        ))}
      </div>
    </>
  )
}

export function AttackRoutes({ rows }: { rows: MapRound[] }) {
  const { t } = useTranslation()
  const map = useMap()
  const [routeId, setRouteId] = useState<string>()
  const panel = useRef<HTMLElement>(null)
  const routes = (map.radar?.routes ?? []).map((route) => ({
    ...route, rows: rows.filter((r) => r.entry.route === route.id && r.entry.site === route.site),
  })).filter((r) => r.rows.length)
  const selected = routes.find((r) => r.id === routeId)
  const missing = rows.filter((r) => r.entry.reason === 'missing')
  const known = rows.length - missing.length
  const entries = rows.filter((r) => r.entry.seconds !== null).length

  function pick(route: Route) {
    const next = route === selected ? undefined : route.id
    setRouteId(next)
    map.setHidden(false)
    if (next && !route.segments.some((s) => s.floor === map.floor)) map.setFloor(route.segments[0].floor)
    requestAnimationFrame(() => {
      panel.current?.focus({ preventScroll: true })
      if (window.matchMedia('(max-width: 1023.98px)').matches) panel.current?.scrollIntoView({ block: 'start' })
    })
  }

  return (
    <>
      <MapPanel map={map} heading={t('map.tRoutes')}
        legend={routes.length ? <><span className="map-ink">→</span> {t('map.chooseRoute')}</>
          : !known ? t('map.missing') : entries ? t('map.unknownRoute') : t('map.noEntries')}
        meta={<>{t('map.entries')} {known ? entries + ' / ' + known : '—'}</>}>
        <Arrows routes={routes} selected={selected} pick={pick} floor={map.floor} />
      </MapPanel>
      <aside className="flex min-w-0 flex-col gap-4">
        <Card className="map-card scroll-mt-3" ref={panel} tabIndex={-1} aria-live="polite">
          {selected ? <RouteRounds key={selected.id} route={selected} clear={() => pick(selected)} />
            : <Distribution routes={routes} pick={pick} rows={rows} />}
        </Card>
        <PacePanel title={t('map.pace')} total={rows.length} missing={missing}
          groups={['fast', 'normal', 'slow', 'no_entry'].map((pace) => ({
            title: t(`map.${pace}`), rows: rows.filter((r) => r.entry.pace === pace),
          }))} />
      </aside>
    </>
  )
}
