import { useEffect, useState } from 'react'
import { useTranslation } from 'react-i18next'

import { Button } from '@/components/ui/button'
import { Card } from '@/components/ui/card'
import type { Point } from '@/lib/advanced'
import { exactClock } from '@/lib/format'
import { useReport } from '../ReportPage'
import { MapPanel, useMap } from './MapPanel'
import { type MapRound, percent, playbackStops, pushesBy } from './model'
import { type Pin, Pins } from './Pins'
import { PacePanel, useLabel } from './shared'

function center(points: Point[]): Point {
  const xs = points.map(([x]) => x)
  const ys = points.map(([, y]) => y)
  return [(Math.min(...xs) + Math.max(...xs)) / 2, (Math.min(...ys) + Math.max(...ys)) / 2]
}

export function DefensePace({ rows }: { rows: MapRound[] }) {
  const { t } = useTranslation()
  const { mapActive, dialogOpen } = useReport()
  const label = useLabel()
  const map = useMap()
  const stops = playbackStops(rows)
  const last = stops.length - 1
  const [step, setStep] = useState(last)
  const [playing, setPlaying] = useState(false)
  const cutoff = stops[step] ?? 20
  const full = step === last
  const { pushed, rest, missing, counts, known } = pushesBy(rows, cutoff)
  const ratio = percent(pushed.length, known)
  const zones = map.radar?.pushes.filter((zone) => zone.floor === map.floor) ?? []
  const pins: Pin[] = zones.map(({ id, polygon }) => ({
    key: id, point: center(polygon), text: label(id) + (known ? ' ×' + (counts.get(id) ?? 0) : ' —'), kind: 'zone',
    muted: !counts.has(id),
  }))

  // 每次只推进到下一个事件时刻。同刻的回合一起出现，暂停时不保留待执行的定时器。
  useEffect(() => {
    if (!playing) return
    if (!mapActive || dialogOpen || full) {
      setPlaying(false)
      return
    }
    const timer = window.setTimeout(() => setStep(step + 1), 1100)
    return () => window.clearTimeout(timer)
  }, [playing, step, full, mapActive, dialogOpen])

  function seek(next: number) {
    setPlaying(false)
    setStep(next)
    map.setHidden(false)
  }

  function play() {
    if (full) setStep(0)
    map.setHidden(false)
    setPlaying(!playing)
  }

  return (
    <>
      <MapPanel map={map} heading={t('map.ctPace')} onHide={() => setPlaying(false)}
        legend={<><span className="map-ink">■</span> {t('map.pushes')}</>}
        meta={<>{t('map.push')} {known ? pushed.length + ' / ' + known : '—'}</>}
        tools={!!stops.length && (
          <div className="flex flex-wrap items-center gap-2 border border-border bg-bg-hero p-2 md:gap-3">
            <Button variant="secondary" className="map-action" onClick={play}>
              <span aria-hidden="true" className="mr-1">{playing ? 'Ⅱ' : '▶'}</span>
              {playing ? t('map.pause') : t('map.play')}
            </Button>
            <input type="range" min={0} max={last} value={step} step={1} aria-label={t('map.step')}
              aria-valuetext={exactClock(cutoff)} className="h-9 min-w-14 flex-1 cursor-pointer accent-side-ct"
              onChange={(event) => seek(event.currentTarget.valueAsNumber)} />
            <span className="map-ink text-right font-mono text-aux">{exactClock(cutoff)}</span>
            <Button variant="secondary" className="map-action" onClick={() => seek(last)}>{t('map.end')}</Button>
          </div>
        )}>
        <svg viewBox="0 0 1024 1024" className="map-layer pointer-events-none" aria-hidden="true">
          {zones.map(({ id, polygon }) => (
            <polygon key={id} points={polygon.join(' ')} stroke="var(--ct)" strokeWidth="3" strokeDasharray="10 5"
              fill="var(--ct)" fillOpacity={Math.min(0.85, 0.08 + (counts.get(id) ?? 0) * 0.2)} />
          ))}
        </svg>
        <Pins pins={pins} />
      </MapPanel>
      <aside className="flex min-w-0 flex-col gap-4">
        <Card className="map-card" aria-live="polite">
          <div className="map-row">
            <h2 className="map-title">{t('map.push')}</h2>
            <span className="map-note">{full ? t('map.allRounds') : t('map.until', { time: exactClock(cutoff) })}</span>
          </div>
          <div className="map-row font-display leading-none font-semibold">
            <span className="map-ink text-score">
              {known ? <>{pushed.length}<span className="text-num text-text-3"> / {known}</span></> : '—'}
            </span>
            {known > 0 && <span className="text-section">{ratio}</span>}
          </div>
          <span className="h-1 bg-border-strong">
            <span className="map-bar" style={{ width: known ? pushed.length * 100 / known + '%' : 0 }} />
          </span>
          <p className="text-aux text-text-2">
            {!known ? t('map.missing') : stops.length ? t('map.elapsed') : t('map.noPush')}
          </p>
        </Card>
        <PacePanel ct title={full ? t('map.breakdown') : t('map.soFar')} total={rows.length} missing={missing}
          groups={[
            { title: t('map.push'), rows: pushed },
            { title: full ? t('map.hold') : t('map.pending'), rows: rest },
          ]} />
      </aside>
    </>
  )
}
