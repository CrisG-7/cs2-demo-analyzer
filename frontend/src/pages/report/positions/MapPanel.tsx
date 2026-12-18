import { type ReactNode, useRef, useState } from 'react'
import { useTranslation } from 'react-i18next'

import { Button } from '@/components/ui/button'
import { Card } from '@/components/ui/card'
import { mapTitle } from '@/lib/format'
import { useReport } from '../ReportPage'
import { useLabel } from './shared'

export function revealPanel(node: HTMLElement | null, narrowOnly = false) {
  const narrow = window.matchMedia('(max-width: 735px)').matches
  if (!node || (narrowOnly && !narrow)) return
  node.focus({ preventScroll: true })
  if (narrow) node.scrollIntoView({ block: 'start' })
}

export function useMap() {
  const { report, pushZone } = useReport()
  const { radar } = report.advanced
  const [floor, setFloor] = useState(radar?.pushes.find((z) => z.id === pushZone)?.floor ?? radar?.floors[0]?.id)
  const [hidden, setHidden] = useState(false)
  const [failure, setFailure] = useState<string>()
  const ref = useRef<HTMLElement>(null)
  const image = radar?.floors.find((f) => f.id === floor)?.image
  return { radar, floor, setFloor, hidden, setHidden, ref, image, failed: !image || failure === image, setFailure }
}

type MapProps = {
  map: ReturnType<typeof useMap>
  heading: ReactNode
  children: ReactNode
  legend: ReactNode
  keepLegendOnError?: boolean
  roster?: ReactNode
  footer?: ReactNode
}

export function MapPanel({ map, heading, children, legend, keepLegendOnError, roster, footer }: MapProps) {
  const { t } = useTranslation()
  const label = useLabel()
  const { report, tab } = useReport()
  const { radar, image, floor, hidden, failed, setFailure } = map
  const [retry, setRetry] = useState(0)
  const title = t('map.radar', { name: mapTitle(report.map) })
  const [loaded, setLoaded] = useState<string>()

  return (
    <Card ref={map.ref} tabIndex={-1} className="map-card scroll-mt-3">
      <div className="map-row map-heading">{heading}</div>
      {radar && radar.floors.length > 1 && (
        <div className="map-section">
          <div role="group" aria-label={t('map.floor')} className="map-segment w-fit">
            {radar.floors.map((f) => (
              <Button key={f.id} variant="segment" aria-pressed={floor === f.id}
                onClick={() => map.setFloor(f.id)}>{label(f.id)}</Button>
            ))}
          </div>
        </div>
      )}
      {!radar || failed ? (
        <div className="flex flex-wrap items-center justify-center gap-3 border border-dashed border-border-strong p-5 text-text-2">
          <span role="status">{t('map.unavailable')}</span>
          {image && <Button variant="secondary" className="min-h-11" onClick={() => {
            setLoaded(undefined)
            setFailure(undefined)
            setRetry(retry + 1)
          }}>{t('common.retry')}</Button>}
        </div>
      ) : (
        <div role="group" aria-label={title} className="map-base relative isolate box-content aspect-square overflow-hidden bg-bg">
          <img alt={title} key={image} src={retry ? image + '?retry=' + retry : image} width={1024} height={1024}
            onError={() => { setLoaded(undefined); setFailure(image) }} onLoad={() => setLoaded(image)}
            className="absolute inset-0 size-full object-contain" />
          {!hidden && loaded === image && (
            <>
              {tab === 'positions' ? radar.sites.filter((site) => site.floor === floor).map(({ point, site }) => (
                <b key={site} data-landmark="" className="map-letter" aria-hidden="true"
                  style={{ left: point[0] / 10.24 + '%', top: point[1] / 10.24 + '%' }}>{site}</b>
              )) : <svg className="map-layer pointer-events-none" aria-hidden="true" viewBox="0 0 1024 1024">
                {radar.sites.filter((site) => site.floor === floor).map(({ point, site }) => (
                  <text data-landmark="" key={site} x={point[0]} y={point[1]} className="map-site">{site}</text>
                ))}
                {radar.spawns.filter((spawn) => spawn.floor === floor).map(({ point, side }) => (
                  <text data-landmark="" key={side} x={point[0]} y={point[1]} className="map-spawn">{label(side + 'Spawn')}</text>
                ))}
              </svg>}
              {children}
            </>
          )}
        </div>
      )}
      {roster}
      {(!failed || keepLegendOnError) && (
        <div className="map-row map-legend">
          <span className="min-w-0 flex-1">{legend}</span>
          {!failed && (
            <button type="button" className="map-link" aria-pressed={hidden}
              onClick={() => map.setHidden(!hidden)}>{hidden ? t('map.show') : t('map.hide')}</button>
          )}
        </div>
      )}
      {footer}
    </Card>
  )
}
