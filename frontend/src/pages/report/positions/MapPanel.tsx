import { type ReactNode, useRef, useState } from 'react'
import { useTranslation } from 'react-i18next'

import { Button } from '@/components/ui/button'
import { Card } from '@/components/ui/card'
import { mapTitle } from '@/lib/format'
import { useReport } from '../ReportPage'
import { useLabel } from './shared'

export function useMap() {
  const { report } = useReport()
  const { radar } = report.advanced
  const [floor, setFloor] = useState(radar?.floors[0]?.id)
  const [hidden, setHidden] = useState(false)
  const [failure, setFailure] = useState<string>()
  const ref = useRef<HTMLElement>(null)
  const image = radar?.floors.find((f) => f.id === floor)?.image

  function reveal() {
    setHidden(false)
    if (window.matchMedia('(max-width: 1023.98px)').matches) {
      requestAnimationFrame(() => {
        ref.current?.focus({ preventScroll: true })
        ref.current?.scrollIntoView({ block: 'start' })
      })
    }
  }
  return { radar, floor, setFloor, hidden, setHidden, ref, reveal, image, failed: !image || failure === image, setFailure }
}

type MapProps = {
  map: ReturnType<typeof useMap>
  heading: ReactNode
  children: ReactNode
  legend: ReactNode
  meta?: ReactNode
  tools?: ReactNode
  footer?: ReactNode
  onHide?: () => void
}

export function MapPanel({ map, heading, children, legend, meta, tools, footer, onHide }: MapProps) {
  const { t } = useTranslation()
  const label = useLabel()
  const { report } = useReport()
  const { radar, image, floor, hidden, failed, setFailure } = map
  const [retry, setRetry] = useState(0)
  const title = t('map.radar', { name: mapTitle(report.map) })
  const [loaded, setLoaded] = useState<string>()

  return (
    <Card ref={map.ref} tabIndex={-1} className="map-card scroll-mt-3">
      <div className="map-row">
        {typeof heading === 'string' ? <h2 className="map-title md:text-section">{heading}</h2> : heading}
        {radar && image && !failed && (
          <Button variant="secondary" className="map-action" aria-pressed={hidden}
            onClick={() => {
              if (!hidden) onHide?.()
              map.setHidden(!hidden)
            }}>{hidden ? t('map.show') : t('map.hide')}</Button>
        )}
      </div>
      {radar && radar.floors.length > 1 && (
        <div role="group" aria-label={t('map.floor')} className="map-segment w-fit">
          {radar.floors.map((f) => (
            <Button key={f.id} variant="segment" aria-pressed={floor === f.id}
              onClick={() => map.setFloor(f.id)}>{label(f.id)}</Button>
          ))}
        </div>
      )}
      {tools}
      {!radar || failed ? (
        <div className="flex flex-wrap items-center justify-center gap-3 border border-dashed border-border-strong p-5 text-text-2">
          <span role="status">{t('map.unavailable')}</span>
          {image && <Button variant="secondary" onClick={() => {
            setLoaded(undefined)
            setFailure(undefined)
            setRetry(retry + 1)
          }}>{t('common.retry')}</Button>}
        </div>
      ) : (
        <div role="group" aria-label={title} className="relative isolate aspect-square overflow-hidden bg-bg max-md:-mx-2">
          <img alt={title} key={image} src={retry ? image + '?retry=' + retry : image} width={1024} height={1024}
            onError={() => setFailure(image)} onLoad={() => setLoaded(image)}
            className="absolute inset-0 size-full object-contain" />
          {!hidden && loaded === image && (
            <>
              <svg className="map-layer pointer-events-none" aria-hidden="true" viewBox="0 0 1024 1024">
                {radar.sites.filter((site) => site.floor === floor).map(({ point, site }) => (
                  <text data-landmark="" key={site} x={point[0]} y={point[1]} className="map-site">{site}</text>
                ))}
                {radar.spawns.filter((spawn) => spawn.floor === floor).map(({ point, side }) => (
                  <text data-landmark="" key={side} x={point[0]} y={point[1]} className="map-spawn">{side} SPAWN</text>
                ))}
              </svg>
              {children}
            </>
          )}
        </div>
      )}
      <div className="map-row text-aux text-text-2 max-md:text-label">
        {!failed && <span>{hidden ? title : legend}</span>}
        <span className="font-mono text-label">{meta}</span>
      </div>
      {footer}
    </Card>
  )
}
