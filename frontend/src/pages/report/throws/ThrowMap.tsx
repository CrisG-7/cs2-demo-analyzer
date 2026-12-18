import { useState, type PointerEvent, type MouseEvent } from 'react'
import { GameIcon } from '@/components/ui/game-icon'
import { closest, distance, grid, inCircle, type Labels, type Mode } from './model'
import type { FlightPoint, Origin, Throw, ThrowDetail } from './types'

type MapProps = {
  items: Throw[]
  floor: string
  labels: Labels
  mode: Mode
  pin: Origin | null
  hover?: Throw
  onPin: (point: Origin | null) => void
  onOpen: (item: Throw) => void
}

// 所有距离都在原始 1024 雷达空间内求值，不按格号或屏幕像素圈选。
export function Distribution({ items, floor, labels, mode, pin, hover, onPin, onOpen }: MapProps) {
  const [over, setOver] = useState<Throw>()
  const hit = (e: PointerEvent<SVGSVGElement> | MouseEvent<SVGSVGElement>) => {
    const r = e.currentTarget.getBoundingClientRect()
    const x = (e.clientX - r.left) * 1024 / r.width, y = (e.clientY - r.top) * 1024 / r.height
    return closest(items, mode, { x, y, floor, seconds: 0 })
  }
  const point = (over ?? hover)?.[mode]
  return (
    <>
      <svg viewBox="0 0 1024 1024" className="map-layer cursor-crosshair" aria-hidden="true"
        onPointerMove={e => setOver(hit(e))} onPointerLeave={() => setOver(undefined)}
        onClick={e => {
          const item = hit(e)
          setOver(undefined)
          if (item && pin && distance(item[mode], pin) <= 36) onOpen(item)
          else onPin(item?.[mode] ?? null)
        }}>
        {items.map(item => {
          const p = item[mode]
          if (!p || p.floor !== floor) return null
          const solid = mode === 'start' || item.confirmed
          return <circle key={item.id} data-kind={item.kind} cx={p.x} cy={p.y} r="8"
            fill={solid ? 'var(--ink)' : 'var(--panel)'} stroke={solid ? 'var(--bg)' : 'var(--ink)'}
            strokeWidth={solid ? 2 : 4} opacity={!pin || distance(p, pin) <= 36 ? 1 : .16}/>
        })}
        {pin && <circle cx={pin.x} cy={pin.y} r="36" fill="none" stroke="var(--text)" strokeWidth="3"/>}
        {point?.floor === floor && <circle cx={point.x} cy={point.y} r="22" fill="none" stroke="var(--text)" strokeWidth="4"/>}
      </svg>
      {over && point?.floor === floor && (
        <span className="throws-tip" style={{left: Math.max(24, Math.min(76, point.x / 10.24)) + '%',
          top: (point.y > 130 ? point.y - 85 : point.y + 85) / 10.24 + '%'}}>
          {grid(point)} · {labels.tx('附近', 'Nearby')} {inCircle(items, mode, point).length}
        </span>
      )}
    </>
  )
}

const line = (points: FlightPoint[]) => points.map(p => p.x + ',' + p.y).join(' ')

export function Flight({ item, floor, at, labels }: {
  item: ThrowDetail; floor: string; at: number; labels: Labels
}) {
  const { start, end } = item
  const parts = item.segments.filter(segment => segment[0].floor === floor)
  const current = parts.find(segment => segment[0].seconds <= at && at <= segment.at(-1)!.seconds)
  const inAir = current?.findLast(p => p.seconds <= at)
  return <>
    <svg data-kind={item.kind} viewBox="0 0 1024 1024" className="map-layer pointer-events-none" aria-hidden="true">
      {parts.map(segment =>
        <g key={segment[0].seconds} strokeLinejoin="round" strokeLinecap="round" fill="none">
          <polyline points={line(segment)} stroke="var(--text)" strokeWidth="4" strokeDasharray="9 10"/>
          <polyline points={line(segment.filter(p => p.seconds <= at))} stroke="var(--ink)" strokeWidth="6"/>
        </g>
      )}
      {start?.floor === floor && <circle cx={start.x} cy={start.y} r="11" fill="var(--bg)" stroke="white" strokeWidth="4"/>}
      {item.bounces.filter(p => p.floor === floor).map(p =>
        <rect key={p.seconds} transform={'translate(' + p.x + ',' + p.y + ') rotate(45)'} x="-7" y="-7" width="14" height="14"
          fill={p.seconds <= at ? 'var(--ink)' : 'var(--bg)'} stroke="white" strokeWidth="3"/>
      )}
      {end?.floor === floor && <circle cx={end.x} cy={end.y} r="13" fill={item.confirmed ? 'var(--ink)' : 'var(--bg)'}
        stroke={item.confirmed ? 'white' : 'var(--ink)'} strokeWidth="4"/>}
    </svg>
    {inAir && <span className="throws-flight" style={{ left: inAir.x / 10.24 + '%', top: inAir.y / 10.24 + '%' }}>
      {item.weapon ? <GameIcon asset={item.weapon} label={labels.weapon(item)} className="size-7"/> : labels.weapon(item)}
    </span>}
  </>
}
