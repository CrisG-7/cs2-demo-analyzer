import { useRef, useState } from 'react'
import { useTranslation } from 'react-i18next'

import { Card } from '@/components/ui/card'
import { GroupRows, RoundRows, RoundTypes } from './Distribution'
import { MapPanel, revealPanel, useMap } from './MapPanel'
import { type MapRound, attackGroups, destination } from './model'
import { RouteDiagram } from './RouteDiagram'
import { type Route, type Selection, type Variant, routePlan, selectRoute } from './routeMap'
import { Coverage, EntryTime, PanelHeading, Ratio, useRouteName } from './shared'

export function AttackRoutes({ rows }: { rows: MapRound[] }) {
  const { t } = useTranslation()
  const name = useRouteName()
  const map = useMap()
  const panel = useRef<HTMLElement>(null)
  const [selection, setSelection] = useState<Selection>()
  const routes = routePlan(rows, map.radar)
  const active = routes.find((route) => route.key === selection?.group)
  const variant = active?.variants.find((branch) => branch.key === selection?.variant)
  const matches = active?.variants.length ? variant : active
  const known = rows.filter((r) => r.entry.reason !== 'missing')
  const entered = known.filter((r) => r.entry.reason !== 'no_entry').length
  const hasLines = routes.some((r) => r.segments.length)
  const groupName = (route: Route) => name(route.rows[0].entry, 'group')
  const variantName = (branch: Variant) => name(branch.rows[0].entry, 'variant')

  function choose(group?: Route, branch?: Variant) {
    const next = selectRoute(selection, group, branch)
    setSelection(next)
    map.setHidden(false)
    // 从另一层的列表选独有出口时切到有证据的楼层；手动切层保留两级选择。
    const segments = (next?.variant ? branch : group)?.segments
    if (next && segments?.length && !segments.some((s) => s.floor === map.floor)) map.setFloor(segments[0].floor)
    requestAnimationFrame(() => revealPanel(panel.current))
  }

  return (
    <>
      <MapPanel map={map} heading={
        <>
          <h2 className="map-title map-ink">{t('map.tRoutes')}</h2>
          <span className="map-stat">{t('map.entries')} <Ratio count={entered} total={known.length} /></span>
        </>
      } legend={hasLines ? t('map.arrow') : !known.length ? t('map.missing')
        : entered ? t('map.unknownRoute') : t('map.noEntries')}>
        <RouteDiagram routes={routes} active={active} variant={variant} choose={choose} floor={map.floor} />
      </MapPanel>
      <aside className="map-panels">
        <Card className="map-card scroll-mt-3" ref={panel} tabIndex={-1} aria-live="polite">
          <PanelHeading title={variant ? variantName(variant) : active ? groupName(active) : t('map.tRoutes')}>
            {active ? (
              <div className="map-row">
                {variant && <button type="button" className="map-link" onClick={() => choose()}>{t('map.routes')}</button>}
                <button type="button" className="map-link" onClick={() => choose(active)}>
                  <span aria-hidden="true">← </span>{variant ? groupName(active) : t('map.routes')}
                </button>
              </div>
            ) : <span className="map-note">{t('map.firstEntry')}</span>}
          </PanelHeading>
          <Coverage known={known.length} total={rows.length} />
          {matches ? (
            <>
              <RoundRows key={JSON.stringify(selection)} group={matches} details={({ entry }) =>
                entry.seconds === null ? <strong>{name(entry)}</strong> : (
                  <span className="grid min-w-0">
                    <strong className="min-w-0"><EntryTime entry={entry} /></strong>
                    <span className="map-note">{t(`map.${entry.pace}`)}</span>
                  </span>
                )} />
            </>
          ) : active ? (
            <>
              <div className="map-row map-section">
                <h3 className="font-semibold">{t('map.variants')}</h3>
                <span className="map-stat">{t('map.rounds', { count: active.rows.length })}</span>
              </div>
              <GroupRows groups={active.variants} known={active.rows.length} name={variantName}
                choose={(branch) => choose(active, branch)} />
            </>
          ) : (
            <>
              {attackGroups(rows).map(({ key, rows: members }) => (
                <div key={key} className="flex flex-col">
                  {(key === 'toA' || key === 'toB') && (
                    <div className="map-row map-section">
                      <h3 className="font-semibold">{t(`map.${key}`)}</h3>
                      <Ratio count={members.length} total={known.length} />
                    </div>
                  )}
                  <GroupRows groups={routes.filter((r) => destination(r.rows[0].entry) === key)}
                    known={known.length} name={groupName} choose={choose} />
                </div>
              ))}
              <p className="map-section map-note">{t('map.entryNote')}</p>
            </>
          )}
        </Card>
        <RoundTypes rows={rows} />
      </aside>
    </>
  )
}
