import { useTranslation } from 'react-i18next'

import { Card } from '@/components/ui/card'
import type { Radar } from '@/lib/advanced'
import { exactClock } from '@/lib/format'
import { useReport } from '../ReportPage'
import { RoundButton } from '../RoundButton'
import { Distribution, useSelection } from './Distribution'
import { MapPanel, useMap } from './MapPanel'
import { type Group, type MapRound, destination, routeGroups } from './model'
import { type Pin, Pins } from './Pins'
import { Coverage, PanelHeading, Ratio, useLabel, useRouteName } from './shared'

type Route = Radar['routes'][number] & Group
type RouteProps = { routes: Route[]; selected?: string; pick: (group: Group) => void; floor?: string }

function Arrows({ routes, selected, pick, floor }: RouteProps) {
  const label = useLabel()
  const name = useRouteName()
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
          const active = selected === route.key
          const muted = !!selected && !active
          const width = active ? 12 : 9
          const color = active ? 'var(--text)' : 'var(--t)'
          const floors = route.segments.length > 1 ? route.segments.map((s) => label(s.floor)).join(' → ') : ''
          const count = route.rows.length
          const action = () => pick(route)
          pins.push({
            key: route.key, kind: 'route', point: line[0], action, selected: active, muted,
            title: [name(route.rows[0].entry), count, floors].filter(Boolean).join(' · '),
            text: <>
              <span>{label(route.id)}</span><strong className="font-mono">{count}</strong>
              {floors && <span className="w-full text-label-sm">{floors}</span>}
            </>,
          })
          return (
            <g key={route.key} opacity={muted ? 0.42 : 1} onClick={action} className="cursor-pointer"
              strokeLinejoin="round" fill="none">
              <polyline points={line.join(' ')} stroke="var(--bg)" strokeWidth={width + 6} />
              <polyline points={line.join(' ')} stroke={color} strokeWidth={width} />
              <polyline points={line.join(' ')} stroke="transparent" vectorEffect="non-scaling-stroke" strokeWidth={24} />
              <path data-landmark="" transform={`translate(${x}, ${y}) rotate(${angle})`} d="M12 0 L-22 -18 L-22 18 Z"
                fill={color} stroke="var(--bg)" strokeWidth={2} />
            </g>
          )
        })}
      </svg>
      <Pins pins={pins} />
    </>
  )
}

function AttackPace({ rows }: { rows: MapRound[] }) {
  const { t } = useTranslation()
  const { openRound } = useReport()
  const known = rows.filter((r) => r.entry.pace !== 'missing').length
  return (
    <Card className="map-card">
      <PanelHeading title={t('map.pace')}>
        <span className="map-stat">{t('map.rounds', { count: rows.length })}</span>
      </PanelHeading>
      <Coverage known={known} total={rows.length} />
      {['fast', 'normal', 'slow', 'no_entry', 'missing'].map((key) => {
        const members = rows.filter((r) => r.entry.pace === key)
        if (key === 'missing' && !members.length) return null
        return (
          <div className="map-section map-group" key={key}>
            <div className="map-row">
              <h3 className="font-semibold">{t(`map.${key}`)}</h3>
              {key !== 'missing' && <Ratio count={members.length} total={known} />}
            </div>
            {!!members.length && (
              <div className="flex flex-wrap gap-2">
                {members.map(({ round }) => (
                  <RoundButton key={round} round={round} className="map-chip"
                    onOpen={(n, opener) => openRound(n, opener, 'entry')} />
                ))}
              </div>
            )}
          </div>
        )
      })}
    </Card>
  )
}

export function AttackRoutes({ rows }: { rows: MapRound[] }) {
  const { t } = useTranslation()
  const name = useRouteName()
  const map = useMap()
  const selection = useSelection(map)
  const groups = routeGroups(rows)
  const routes: Route[] = []
  for (const group of groups) {
    const { entry } = group.rows[0]
    if (!entry.site || !entry.route || entry.reason === 'missing' || entry.reason === 'no_entry') continue
    const route = map.radar?.routes.find((r) => r.id === entry.route && r.site === entry.site)
    if (route) routes.push({ ...route, ...group })
  }
  const known = rows.filter((r) => r.entry.reason !== 'missing')
  const entered = known.filter((r) => r.entry.reason !== 'no_entry').length

  function choose({ key }: Group) {
    const route = routes.find((r) => r.key === key)
    selection.pick(key, route?.segments.map((s) => s.floor))
  }

  return (
    <>
      <MapPanel map={map} heading={
        <>
          <h2 className="map-title"><b className="map-ink">T</b>　{t('map.tRoutes')}</h2>
          <span className="map-stat">{t('map.entries')} <Ratio count={entered} total={known.length} /></span>
        </>
      } legend={routes.length ? t('map.arrow') : !known.length ? t('map.missing')
        : entered ? t('map.unknownRoute') : t('map.noEntries')}>
        <Arrows routes={routes} selected={selection.selected} pick={choose} floor={map.floor} />
      </MapPanel>
      <aside className="flex min-w-0 flex-col gap-4">
        <Distribution selection={selection} groups={groups} total={rows.length} known={known.length}
          title={t('map.distribution')} hint={t('map.firstEntry')}
          measures={['toA', 'toB', 'no_entry'].map((key) => ({
            title: t(`map.${key}`), count: known.filter((r) => destination(r.entry) === key).length,
          }))}
          name={(group) => name(group.rows[0].entry)} choose={choose} note={t('map.entryNote')}
          details={({ entry }) => entry.seconds === null ? <strong>{name(entry)}</strong> : (
            <span className="grid gap-1">
              <strong className="font-mono">{exactClock(entry.seconds)}</strong>
              <span className="map-note">{t(`map.${entry.pace}`)}</span>
            </span>
          )}
        />
        <AttackPace rows={rows} />
      </aside>
    </>
  )
}
