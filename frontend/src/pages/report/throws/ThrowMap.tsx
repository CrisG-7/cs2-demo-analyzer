import { useState, type PointerEvent, type MouseEvent } from 'react'
import { useTranslation } from 'react-i18next'
import { GameIcon } from '@/components/ui/game-icon'
import { useReport } from '../ReportPage'
import { closest, distance, grid, inCircle, type Labels, type Mode } from './model'
import type { FlightPoint, Origin, Throw, ThrowDetail } from './types'
import './throw-map.css'

type MapProps = {
  items: Throw[]
  floor: string
  mode: Mode
  pin: Origin | null
  hover?: Throw
  onPin: (point: Origin | null) => void
  onOpen: (item: Throw) => void
}

const percent = (value: number) => value / 1024 * 100 + '%'

// 文字用屏幕字号，坐标仍用当前地图、楼层的雷达标定。
function RadarLabels({ floor }: { floor: string }) {
  const { report } = useReport()
  return <div className="throws-axes" aria-hidden="true">
    <div>{Array.from('ABCDEFGHIJKLMNOP', letter => <span key={letter}>{letter}</span>)}</div>
    <div>{Array.from({ length: 16 }, (_, i) => <span key={i}>{i + 1}</span>)}</div>
    {report.advanced.radar?.sites.filter(s => s.floor === floor).map(({ site, point }) =>
      <b key={site} style={{ left: percent(point[0]), top: percent(point[1]) }}>{site}</b>
    )}
  </div>
}

function Ring({ point, radius }: { point: Origin; radius: number }) {
  return <g strokeWidth="2">
    <circle cx={point.x} cy={point.y} r={radius} fill="#ffffff10" stroke="white"/>
    <circle cx={point.x} cy={point.y} r={radius + 3} fill="none" stroke="#101010bf"/>
  </g>
}

// 所有距离都在原始 1024 雷达空间内求值，不按格号或屏幕像素圈选。
export function Distribution({ items, floor, mode, pin, hover, onPin, onOpen }: MapProps) {
  const { t } = useTranslation()
  const [over, setOver] = useState<Throw>()
  const hit = (e: PointerEvent<SVGSVGElement> | MouseEvent<SVGSVGElement>) => {
    const r = e.currentTarget.getBoundingClientRect()
    const x = (e.clientX - r.left) * 1024 / r.width, y = (e.clientY - r.top) * 1024 / r.height
    return closest(items, mode, { x, y, floor, seconds: 0 })
  }
  const active = over ?? hover
  const point = active && items.includes(active) ? active[mode] : null
  const count = over && point ? inCircle(items, mode, point).length : 0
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
          const alpha = !pin || distance(p, pin) <= 36 ? 1 : .18
          return <g key={item.id} data-kind={item.kind} fill="var(--ink)">
            <circle cx={p.x} cy={p.y} r="13" fillOpacity={alpha * 31 / 255}/>
            <circle cx={p.x} cy={p.y} r="7.5" fill={solid ? 'var(--ink)' : '#151515'}
              fillOpacity={solid ? 217 / 255 : 1} stroke={solid ? '#0d0e0ed6' : 'white'}
              strokeWidth="1.7" opacity={alpha}/>
          </g>
        })}
        {pin?.floor === floor && <Ring point={pin} radius={36}/>}
        {/* 列表失焦时会撤下高亮，点按从始至终交给下方的分布图。 */}
        {point?.floor === floor && <g data-kind={active?.kind} pointerEvents="none">
          <Ring point={point} radius={21}/>
          <circle cx={point.x} cy={point.y} r="9" fill="var(--ink)" stroke="#0a0b0ced" strokeWidth="2"/>
        </g>}
      </svg>
      <RadarLabels floor={floor}/>
      {over && point?.floor === floor && (
        <span className="throws-tip" style={{ left: Math.max(26, Math.min(74, point.x / 10.24)) + '%',
          top: Math.max(11, point.y / 10.24) + '%' }}>
          {grid(point)} · {t('throwView.nearby', { count })}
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
  const until = item.endSeconds ?? item.segments.at(-1)?.at(-1)?.seconds
  const done = until == null || at >= until
  // 每段由连续实帧组成。出手、首帧、生效可分属不同时刻，不向前后缺口延长轨迹。
  const parts = item.segments.filter(segment => segment[0].floor === floor)
  const current = parts.find(segment => segment[0].seconds <= at && at <= segment.at(-1)!.seconds)
  const inAir = !done && current?.findLast(p => p.seconds <= at)

  return <>
    <svg data-kind={item.kind} viewBox="0 0 1024 1024" className="map-layer pointer-events-none" aria-hidden="true">
      {parts.map(segment => {
        const path = line(segment)
        const shown = done ? path : line(segment.filter(p => p.seconds <= at))
        return <g key={segment[0].seconds} strokeLinejoin="round" strokeLinecap="round" fill="none">
          <polyline points={path} stroke="#101011db" strokeWidth="10"/>
          <polyline points={path} stroke="#edeef5c9" strokeWidth="3.5" strokeDasharray="8 9"/>
          {shown && <polyline points={shown} stroke="var(--ink)" strokeWidth="5.8"/>}
        </g>
      })}
      {item.bounces.filter(p => p.floor === floor).map(p =>
        <rect key={p.seconds} transform={'translate(' + p.x + ',' + p.y + ') rotate(45)'} x="-6" y="-6" width="12" height="12"
          fill={p.seconds <= at ? 'var(--ink)' : '#19191b'} stroke="white" strokeWidth="2.3"/>
      )}
      {start?.floor === floor && <>
        <circle cx={start.x} cy={start.y} r="11" fill="#101011" stroke="white" strokeWidth="3.5"/>
        <circle cx={start.x} cy={start.y} r="4" fill="white"/>
      </>}
      {end?.floor === floor && <>
        <circle cx={end.x} cy={end.y} r="13" fill={item.confirmed ? 'var(--ink)' : '#171718'} stroke="white" strokeWidth="3"/>
        {done && <Ring point={end} radius={24}/>}
      </>}
    </svg>
    {inAir && <span className="throws-flight" style={{ left: percent(inAir.x), top: percent(inAir.y) }}>
      {item.weapon ? <GameIcon asset={item.weapon} label={labels.weapon(item)}/> : labels.weapon(item)}
    </span>}
    <RadarLabels floor={floor}/>
  </>
}
