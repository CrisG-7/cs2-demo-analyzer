import { useLayoutEffect, useMemo, useRef, useState } from 'react'
import { useTranslation } from 'react-i18next'
import { Button } from '@/components/ui/button'
import { eventClock, mapTitle, roundTag } from '@/lib/format'
import { heatData } from '@/lib/routes'
import { useApi } from '@/lib/useApi'
import { useTeamName } from '@/lib/useTeamName'
import { Panel } from '../Panel'
import { useReport } from '../ReportPage'
import { useMap } from '../positions/MapPanel'
import { useLabel } from '../positions/shared'
import { HeatCanvas } from './HeatCanvas'
import { Places } from './Places'
import { defaults, filterRounds, groupLabel, rank, totalLabel, type Filters, type Group, type HeatData } from './model'
import { modes, useHeatText } from './text'
import './heat.css'

type Change = (patch: Partial<Filters>) => void

function Controls({ filters, change }: { filters: Filters; change: Change }) {
  const { report, roster, playerId, selectHeatPlayer } = useReport()
  const { t } = useTranslation()
  const l = useHeatText()
  const teamName = useTeamName()
  const { round, side, buy, more } = filters
  const buys: Record<Filters['buy'], string> = {
    all: t('map.all'), pistol: t('buy.pistol'), eco: t('buy.eco'), limited: t('map.force'), full: t('buy.full'),
  }
  const applied = [
    round ? { label: roundTag(round), clear: () => change({ round: 0 }) } : null,
    buy !== 'all' ? { label: l.buy + ' · ' + buys[buy], clear: () => change({ buy: 'all' }) } : null,
  ]
  return (
    <>
      <div className="heat-controls">
        <select aria-label={l.player} value={playerId}
          onChange={(e) => {
            const person = roster.find((p) => p.id === e.currentTarget.value)
            if (person) selectHeatPlayer(person.id, person.team)
          }}>
          {roster.map((p) => (
            <option key={p.id} value={p.id}>{teamName(report.teams, p.team)} · {p.name}</option>
          ))}
        </select>
        <div className="map-segment" role="group" aria-label={t('map.side')}>
          {(['all', 'CT', 'T'] as const).map((s) => (
            <Button variant="segment" key={s} aria-pressed={s === side} onClick={() => change({ side: s })}>
              {s === 'all' ? t('map.all') : s}
            </Button>
          ))}
        </div>
        <Button variant="secondary" aria-expanded={more} onClick={() => change({ more: !more })}
          className="min-h-11 sm:ml-auto">{more ? l.less : l.more}</Button>
        {(round !== 0 || side !== 'all' || buy !== 'all') && (
          <button type="button" className="min-h-11 cursor-pointer text-aux text-text-2 hover:text-text"
            onClick={() => change({ round: 0, side: 'all', buy: 'all' })}><span aria-hidden="true">↺ </span>{l.reset}</button>
        )}
      </div>
      {more ? (
        <div className="heat-controls heat-more">
          <label>{l.round}
            <select value={round} onChange={(e) => change({ round: Number(e.currentTarget.value) })}>
              <option value="0">{l.allRounds}</option>
              {report.rounds.map((r) => <option key={r.round} value={r.round}>{roundTag(r.round)}</option>)}
            </select>
          </label>
          <label>{l.buy}
            <select value={buy} onChange={(e) => change({ buy: e.currentTarget.value as Filters['buy'] })}>
              {Object.entries(buys).map(([id, label]) => <option key={id} value={id}>{label}</option>)}
            </select>
          </label>
        </div>
      ) : applied.some(Boolean) && (
        <div className="flex flex-wrap gap-2">
          {applied.map((f) => f && (
            <Button key={f.label} variant="secondary" className="min-h-11" onClick={f.clear}
              aria-label={l.clear + f.label}>{f.label} ×</Button>
          ))}
        </div>
      )}
    </>
  )
}

function HeatPanel({ data, filters, change }: { data: HeatData; filters: Filters; change: Change }) {
  const { report, reupload } = useReport()
  const { t, i18n } = useTranslation()
  const l = useHeatText()
  const map = useMap()
  const label = useLabel()
  const [selectedKey, setSelectedKey] = useState<string>()
  const [loaded, setLoaded] = useState<string>()
  const [attempt, setAttempt] = useState(0)
  const heading = useRef<HTMLButtonElement>(null)
  const { mode, round, side, buy } = filters
  const result = useMemo(() => {
    const rows = filterRounds(data, report.rounds, { mode, round, side, buy, more: false })
    return rank(rows, mode)
  }, [data, report.rounds, mode, round, side, buy])
  const { groups, dots, partial, count, combat } = result
  const selected = groups.find((g) => g.key === selectedKey)
  const missingLocation = groups.some((g) => g.key === 'missing')
  const name = (group: Group) => groupLabel(group, groups, report.advanced.labels,
    i18n.language === 'zh' ? 'zh' : 'en', l.missing, t('map.unknownLocation'))
  const { image, radar, floor, failed, setFailure, setFloor } = map

  useLayoutEffect(() => { setSelectedKey(undefined) }, [result])

  function select(group?: Group) {
    setSelectedKey(group?.key)
    if (group?.floor) setFloor(group.floor)
    if (group) requestAnimationFrame(() => {
      heading.current?.focus({ preventScroll: true })
      if (window.matchMedia('(max-width: 767.98px)').matches) {
        heading.current?.scrollIntoView({ block: 'start' })
      }
    })
  }

  return (
    <>
      <div className="heat-grid">
        <Panel>
          <div className="heat-header">
            <div className="heat-modes" role="group" aria-label={t('map.view')}>
              {modes.map((key) => (
                <button key={key} type="button" aria-pressed={mode === key} onClick={() => change({ mode: key })}>
                  {l.modes[key]}
                </button>
              ))}
            </div>
            <span aria-live="polite" className="font-mono text-label text-text-2 whitespace-nowrap">
              {t('map.rounds', { count })}
            </span>
          </div>
          {data.radar && radar && radar.floors.length > 1 && (
            <div className="map-segment m-2 w-fit" role="group" aria-label={t('map.floor')}>
              {radar.floors.map((f) => (
                <Button key={f.id} variant="segment" aria-pressed={f.id === floor} onClick={() => setFloor(f.id)}>
                  {label(f.id)}
                </Button>
              ))}
            </div>
          )}
          {(!data.radar || !radar || !image || failed) ? (
            <div className="m-auto flex min-h-48 items-center justify-center gap-3 p-4 text-text-2" role="status">
              {t('map.unavailable')}
              {data.radar && image && (
                <Button variant="secondary" className="min-h-11" onClick={() => {
                  setLoaded(undefined)
                  setFailure(undefined)
                  setAttempt(attempt + 1)
                }}>{t('common.retry')}</Button>
              )}
            </div>
          ) : (
            <div className="heat-field">
              <img alt={t('map.radar', { name: mapTitle(report.map) })} width={1024} height={1024}
                key={image} src={attempt ? image + '?retry=' + attempt : image}
                onLoad={() => setLoaded(image)} onError={() => setFailure(image)} />
              {loaded === image && (
                <>
                  <HeatCanvas dots={dots} mode={mode} selected={selected} floor={floor} label={l.modes[mode]}
                    onSelect={select} tooltip={(g) => name(g) + ' · ' + totalLabel(g.value, mode)
                      + (mode === 'visits' ? ' / ' + (count - g.missing) : '')} />
                  <svg className="map-layer pointer-events-none" aria-hidden="true" viewBox="0 0 1024 1024">
                    {radar.sites.filter((s) => s.floor === floor).map(({ site, point }) => (
                      <text key={site} className="map-site" x={point[0]} y={point[1]}>{site}</text>
                    ))}
                  </svg>
                </>
              )}
            </div>
          )}
          <div className="heat-caption border-t border-border">
            <div className="flex shrink-0 items-center gap-1">{l.low}<i className="heat-scale" />{l.high}</div>
            <span className="text-right">{l.legend[mode]}</span>
          </div>
        </Panel>
        <Places result={result} mode={mode} selected={selected} select={select} name={name} heading={heading} />
      </div>
      {(partial.length > 0 || missingLocation) && (
        <div className="flex flex-wrap items-start justify-between gap-3 border border-border bg-panel p-3 text-aux text-text-2">
          {!!partial.length && (
            <details className="min-w-0 flex-1">
              <summary className="min-h-11 cursor-pointer py-2">
                {combat ? l.partialEvents : l.partial} · {partial.map((r) => roundTag(r.round)).join(' ')}
                {!combat && ' · ' + l.ranges}
              </summary>
              {!combat && partial.map((r) => (
                <div className="mb-2 flex flex-wrap gap-x-3 font-mono text-label" key={r.round}>
                  <strong>{roundTag(r.round)}</strong>
                  {r.coverage.length ? r.coverage.map(([from, to]) => (
                    <span className="whitespace-nowrap" key={from}>{eventClock(from)}–{eventClock(to)}</span>
                  )) : t('map.missing')}
                </div>
              ))}
            </details>
          )}
          {missingLocation && <span className="py-2">{l.missing}</span>}
          {report.id !== 'example' && <Button variant="secondary" className="min-h-11" onClick={reupload}>{l.reupload}</Button>}
        </div>
      )}
    </>
  )
}

export function HeatTab() {
  const { report, playerId, transfer } = useReport()
  const { data, error, retry } = useApi<HeatData>(heatData(report.id, playerId))
  const { t } = useTranslation()
  const l = useHeatText()
  const [filters, setFilters] = useState<Filters>(() => {
    const saved = transfer.current
    const previous = saved.heatPlayer ? saved.heatWithRound : saved.heat
    return { ...defaults, ...previous as Partial<Filters> }
  })

  useLayoutEffect(() => {
    transfer.current.heatWithRound = filters
    transfer.current.heat = { ...filters, round: 0 }
  }, [filters, transfer])

  const change = (patch: Partial<Filters>) => setFilters((prev) => ({ ...prev, ...patch }))
  return (
    <section aria-label={l.heat} className="heat-root">
      <Controls filters={filters} change={change} />
      {error ? (
        <div role="alert" className="flex flex-wrap items-center gap-3">
          {t('common.loadFailed')}
          <Button variant="secondary" className="min-h-11" onClick={retry}>{t('common.retry')}</Button>
        </div>
      ) : !data || data.id !== playerId ? <p role="status">{t('common.loading')}</p>
        : <HeatPanel key={playerId} data={data} filters={filters} change={change} />}
    </section>
  )
}
