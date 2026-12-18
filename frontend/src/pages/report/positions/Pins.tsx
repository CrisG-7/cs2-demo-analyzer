import { type ReactNode, useLayoutEffect, useRef, useState } from 'react'

import type { Point } from '@/lib/advanced'
import { cn } from '@/lib/utils'

export type Pin = {
  key: string
  point: Point
  text: ReactNode
  action?: (opener: HTMLElement) => void
  title?: string
  kind: 'alive' | 'dead' | 'zone' | 'route'
  selected?: boolean
  muted?: boolean
}

type Box = { x: number; y: number; w: number; h: number }
type Metrics = { size: number; landmarks: Box[]; labels: { w: number; h: number }[] }

function intersects(a: Box, b: Box) {
  return a.x < b.x + b.w + 3 && a.x + a.w + 3 > b.x && a.y < b.y + b.h + 3 && a.y + a.h + 3 > b.y
}

// 只移动姓名牌，标记本身始终在 1024 坐标系中的实际位置。
// 用实际渲染尺寸找最近空位，换语言、字体加载和屏幕旋转都重新排布。
function place(pins: Pin[], { size, labels, landmarks }: Metrics) {
  const points = pins.map(({ point }) => ({ x: point[0] * size / 1024, y: point[1] * size / 1024 }))
  const taken: Box[] = points.map(({ x, y }) => ({ x: x - 7, y: y - 7, w: 14, h: 14 }))
  taken.push(...landmarks)
  return points.map(({ x, y }, i) => {
    const { w, h } = labels[i]
    let best = { x: 0, y: 0, w, h }
    let score = Infinity
    for (const left of [x + 12, x - w - 12, x - w / 2, 4, size - w - 4]) {
      for (let offset = 0; offset < size; offset += 8) {
        if (offset > score + h) break
        for (const top of [y - h / 2 - offset, y - h / 2 + offset]) {
          const box = {
            x: Math.max(4, Math.min(left, size - w - 4)),
            y: Math.max(4, Math.min(top, size - h - 4)), w, h,
          }
          const distance = Math.hypot(Math.max(box.x - x, x - box.x - w, 0), Math.max(box.y - y, y - box.y - h, 0))
          const cost = distance + taken.filter((rect) => intersects(rect, box)).length * size
          if (cost < score) {
            score = cost
            best = box
          }
        }
      }
    }
    taken.push(best)
    return { ...best, anchorX: x, anchorY: y }
  })
}

export function Pins({ pins }: { pins: Pin[] }) {
  const element = useRef<HTMLDivElement>(null)
  const [metrics, setMetrics] = useState<Metrics>({ size: 0, landmarks: [], labels: [] })
  useLayoutEffect(() => {
    const container = element.current!
    const nodes = Array.from(container.querySelectorAll<HTMLElement>('[data-pin]'))
    function measure() {
      const { width: size, left, top } = container.getBoundingClientRect()
      if (!size) return
      const landmarks = Array.from(container.parentElement!.querySelectorAll('[data-landmark]'), (node) => {
        const box = node.getBoundingClientRect()
        return { x: box.left - left, y: box.top - top, w: box.width, h: box.height }
      })
      setMetrics({ size, landmarks, labels: nodes.map((n) => ({ w: n.offsetWidth, h: n.offsetHeight })) })
    }
    measure()
    const observer = new ResizeObserver(measure)
    observer.observe(container)
    nodes.forEach((n) => observer.observe(n))
    return () => observer.disconnect()
  }, [pins])

  const boxes = pins.length === metrics.labels.length && metrics.size ? place(pins, metrics) : []
  return (
    <div ref={element} className="map-layer pointer-events-none">
      <svg className="map-layer" aria-hidden="true">
        {boxes.map(({ x, y, w, h, anchorX, anchorY }, i) => (
          <line key={pins[i].key} x1={anchorX} y1={anchorY} x2={Math.max(x, Math.min(x + w, anchorX))}
            y2={Math.max(y, Math.min(y + h, anchorY))}
            stroke={pins[i].muted ? 'var(--text-2)' : 'var(--side)'} strokeWidth="1.5" />
        ))}
      </svg>
      {pins.map(({ key, kind, text, point, action, title, selected, muted }, i) => {
        const box = boxes[i]
        const props = {
          'data-pin': kind,
          style: { left: box?.x, top: box?.y, visibility: box ? 'visible' as const : 'hidden' as const },
          className: cn('map-pin', muted && 'muted'),
        }
        return (
          <div key={key}>
            {(kind === 'alive' || kind === 'dead') && (
              <span aria-hidden="true" className={kind === 'alive' ? 'map-square' : 'map-cross'}
                style={{ left: point[0] / 10.24 + '%', top: point[1] / 10.24 + '%' }}>
                {kind === 'dead' ? '×' : null}
              </span>
            )}
            {action ? (
              <button type="button" {...props} title={title} aria-label={title} aria-pressed={selected} onClick={(e) => action(e.currentTarget)}>
                {text}
              </button>
            ) : <span {...props}>{text}</span>}
          </div>
        )
      })}
    </div>
  )
}
