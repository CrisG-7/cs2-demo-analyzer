import { type ReactNode, useLayoutEffect, useRef, useState } from 'react'

import type { Point } from '@/lib/advanced'
import { cn } from '@/lib/utils'
import { type Metrics, place } from './layout'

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

export function Pins({ pins, preview }: { pins: Pin[]; preview?: (key?: string) => void }) {
  const element = useRef<HTMLDivElement>(null)
  const [metrics, setMetrics] = useState<Metrics>({ size: 0, landmarks: [], labels: [] })
  useLayoutEffect(() => {
    const container = element.current!
    const nodes = Array.from(container.querySelectorAll<HTMLElement>('[data-pin]'))
    function measure() {
      const { width: size, left, top } = container.getBoundingClientRect()
      if (!size) return
      const labels = nodes.map(n => ({ w: n.offsetWidth, h: n.offsetHeight }))
      const landmarks = Array.from(container.parentElement!.querySelectorAll('[data-landmark], [data-area]')).flatMap(node => {
        const box = node.getBoundingClientRect()
        // 小分区的边界可能被自己的标签完全挡住。提前预留位置，悬停时标签不会跳开。
        const area = node.getAttribute('data-area')
        if (area) {
          const label = labels[pins.findIndex(p => p.key === area)]
          // 每边至少留出一段完整虚线（5px 线段和 3px 间隔）。
          if (!label || box.width > label.w + 16 || box.height > label.h + 16) return []
        }
        return [{ x: box.left - left, y: box.top - top, w: box.width, h: box.height }]
      })
      setMetrics({ size, landmarks, labels })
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
        {boxes.map(({ x, y, w, h, anchorX, anchorY }, i) => {
          const cx = x + w / 2, cy = y + h / 2
          if (Math.hypot(anchorX - cx, anchorY - cy) < 1) return null
          return <g key={pins[i].key} stroke={pins[i].muted ? 'var(--text-2)' : 'var(--side)'}>
            <line x1={anchorX} y1={anchorY} x2={cx} y2={cy} strokeWidth="1.5"/>
            <circle cx={anchorX} cy={anchorY} r="3" fill="var(--bg)"/>
          </g>
        })}
      </svg>
      {pins.map(({ key, kind, text, action, title, selected, muted }, i) => {
        const box = boxes[i]
        const props = {
          'data-pin': kind,
          style: { left: box?.x, top: box?.y, visibility: box ? 'visible' as const : 'hidden' as const },
          className: cn('map-pin', muted && 'muted'),
        }
        return action ? (
          <button type="button" key={key} {...props} title={title} aria-label={title} aria-pressed={selected}
            onPointerEnter={() => preview?.(key)} onPointerLeave={() => preview?.()}
            onFocus={() => preview?.(key)} onBlur={() => preview?.()} onClick={(e) => action(e.currentTarget)}>
            {text}
          </button>
        ) : <span key={key} {...props}>{text}</span>
      })}
    </div>
  )
}
