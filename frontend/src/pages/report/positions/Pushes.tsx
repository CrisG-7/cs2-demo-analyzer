import { useState } from 'react'
import { useTranslation } from 'react-i18next'

import { Button } from '@/components/ui/button'
import type { Point } from '@/lib/advanced'
import { exactClock, roundTag } from '@/lib/format'
import { useReport } from '../ReportPage'
import { Distribution, RoundTypes, useSelection } from './Distribution'
import { MapPanel, useMap } from './MapPanel'
import { type Group, type MapRound, type Mode, pushEvents, pushGroups } from './model'
import { type Pin, Pins } from './Pins'
import { Ratio, useLabel } from './shared'

function center(polygon: Point[]): Point {
  const x = polygon.map(([x]) => x)
  const y = polygon.map(([, y]) => y)
  return [(Math.max(...x) + Math.min(...x)) / 2, (Math.max(...y) + Math.min(...y)) / 2]
}

export function Pushes({ rows }: { rows: MapRound[] }) {
  const { t } = useTranslation()
  const { report: { advanced: { names } }, pushZone } = useReport()
  const label = useLabel()
  const map = useMap()
  const selection = useSelection(map, pushZone === 'team' ? undefined : pushZone)
  const [preview, setPreview] = useState<string>()
  const [mode, setMode] = useState<Mode>(pushZone ? 'team' : 'all')
  const zones = map.radar?.pushes ?? []
  const { groups, known, hits, missing } = pushGroups(rows, zones.map((z) => z.id), mode)
  const shown = groups.filter((g) => mode === 'all' || g.rows.length)
  if (missing.length) shown.push({ key: 'missing', rows: missing })
  const count = known.length
  const selected = selection.selected
  const pins: Pin[] = []
  const polygons = zones.filter((z) => z.floor === map.floor).map(({ id, polygon }) => {
    const group = groups.find((g) => g.key === id)!
    const active = selected === id
    const empty = !group.rows.length
    const muted = empty || (!!selected && !active)
    const action = empty ? undefined : () => {
      setPreview(undefined)
      selection.pick(id)
    }
    pins.push({
      key: id, point: center(polygon), kind: 'zone', action, muted, selected: active,
      text: <><span>{label(id)}</span><b className="font-mono">{count ? group.rows.length : '—'}</b></>,
    })
    return (
      <polygon key={id} points={polygon.join(' ')} className="map-zone" data-area={empty ? undefined : id} data-preview={preview === id}
        data-active={active} data-muted={muted} data-empty={empty}
        vectorEffect="non-scaling-stroke" onClick={action} />
    )
  })
  const separated = selected === 'Underpass'
    ? shown.find((g) => g.key === selected)?.rows.filter((r) => r.push.separated) : undefined

  function choose({ key }: Group) {
    setPreview(undefined)
    selection.pick(key, zones.filter((z) => z.id === key).map((z) => z.floor))
  }

  function details(row: MapRound) {
    if (selected === 'none') return <strong>{t('map.noPush')}</strong>
    const events = pushEvents(row, mode).filter((e) => selected === 'missing' || selected === e.zone)
    if (!events.length) return <strong>{t('map.missing')}</strong>
    return events.map((e, index) => (
      <span key={index} className="grid gap-1">
        <strong>{e.people.map((id) => names[id] ?? t('map.missing')).join(' + ')}</strong>
        <span className="map-note">{selected === 'missing' && label(e.zone) + ' · '}
          {t(`map.${e.kind}`)} · <span className="font-mono whitespace-nowrap">{exactClock(e.seconds)}</span>
        </span>
      </span>
    ))
  }

  return (
    <>
      <MapPanel map={map} heading={
        <>
          <h2 className="map-title map-ink">{t('map.pushes')}</h2>
          <div role="group" aria-label={t('map.pushes')} className="map-segment">
            {(['all', 'solo', 'team'] as const).map((value) => (
              <Button key={value} variant="segment" aria-pressed={mode === value} onClick={() => {
                if (value !== mode) {
                  setPreview(undefined)
                  setMode(value)
                  selection.reset()
                }
              }}>{t(`map.${value}`)}</Button>
            ))}
          </div>
        </>
      } legend={t('map.pushRule')}>
        <svg viewBox="0 0 1024 1024" className="map-layer" aria-hidden="true">{polygons}</svg>
        <Pins pins={pins} preview={setPreview} />
      </MapPanel>
      <aside className="map-panels">
        <Distribution preview={setPreview} selection={selection} groups={shown} total={rows.length} known={count} title={t('map.pushes')}
          hint={mode === 'all' ? t('map.unique') : <>
            {t(`map.${mode}Push`)} <Ratio count={hits.length} total={count} />
          </>}
          name={({ key }) => key === 'none' ? t('map.noPush') : key === 'missing' ? t('map.missing') : label(key)}
          note={t(mode === 'solo' ? 'map.soloNote' : 'map.pushNote')} choose={choose} details={details}
          footer={separated?.map(({ round, push }) => {
            const upper = push.upper?.map((id) => names[id]).filter(Boolean).join(' + ')
            return <p className="map-section map-note" key={round}>
              {roundTag(round)}　{upper ? t('map.upper', { name: upper }) : t('map.separated')}
            </p>
          })}
        />
        <RoundTypes rows={rows} defense />
      </aside>
    </>
  )
}
