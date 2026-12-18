import { useLayoutEffect, useMemo, useRef, useState, type PointerEvent } from 'react'

import { type Highlight, type ReplayData, type Target, locate } from './model'

type Props = {
  data: ReplayData
  time: number
  events: Highlight[]
  sides: Record<string, { side: string }>
  label: string
  valueText: string
  jump: (target: Target) => void
  seek: (seconds: number) => void
  pause: () => void
  showEvents: (opener: HTMLElement) => void
}

type Mark = { seconds: number; event?: Highlight; lane?: number }

function marks(events: Highlight[], scale: number) {
  // 同一行中相邻刻度可能只差不到一个像素。相近的两笔错开显示，横轴仍对应真实时刻。
  const upper: Mark[] = [{ seconds: 0 }]
  const lower: Mark[] = []
  for (const event of events) {
    const row = event.type === 'kill' ? upper : lower
    const previous = row.at(-1)
    const mark: Mark = { event, seconds: event.seconds }
    if (previous && (mark.seconds - previous.seconds) * scale < 7) {
      previous.lane ??= 0
      mark.lane = 1 - previous.lane
    }
    row.push(mark)
  }
  return [...upper, ...lower]
}

type Gesture = { id: number; x: number; y: number; dragging: boolean }

export function Scrubber({ data, time, events, sides, label, valueText, jump, seek, pause, showEvents }: Props) {
  const rail = useRef<HTMLDivElement>(null)
  const gesture = useRef<Gesture | null>(null)
  const [width, setWidth] = useState(0)
  const duration = data.end - data.start || 1
  const pct = (t: number) => (t - data.start) * 100 / duration + '%'
  const ticks = useMemo(() => marks(events, width / duration), [events, width, duration])

  useLayoutEffect(() => {
    const observer = new ResizeObserver(([entry]) => setWidth(entry.contentRect.width))
    observer.observe(rail.current!)
    return () => observer.disconnect()
  }, [])

  function scrub(x: number) {
    const box = rail.current!.getBoundingClientRect()
    const position = Math.max(0, Math.min(1, (x - box.left) / box.width))
    seek(data.start + position * (data.end - data.start))
  }

  function begin(e: PointerEvent<HTMLInputElement>) {
    if (!e.isPrimary || e.button !== 0) return
    e.preventDefault()
    e.currentTarget.setPointerCapture(e.pointerId)
    e.currentTarget.focus({ preventScroll: true })
    gesture.current = { id: e.pointerId, x: e.clientX, y: e.clientY, dragging: false }
    pause()
  }

  function track(e: PointerEvent<HTMLInputElement>) {
    const start = gesture.current
    if (!start || start.id !== e.pointerId) return
    if (Math.abs(e.clientX - start.x) > 3 || Math.abs(e.clientY - start.y) > 3) start.dragging = true
    if (start.dragging) scrub(e.clientX)
  }

  function end(e: PointerEvent<HTMLInputElement>) {
    track(e)
    const start = gesture.current
    if (!start || start.id !== e.pointerId) return
    gesture.current = null
    if (start.dragging) return
    // 进度条是唯一触控目标。按可见刻度投影定位，无法区分的事件交给原有列表。
    const hits = [...rail.current!.querySelectorAll('.ar-mark')].flatMap((node, i) => {
      const box = node.getBoundingClientRect()
      const dx = Math.abs(start.x - box.left - box.width / 2)
      return start.y >= box.top && start.y < box.bottom && dx <= 3.5 ? [{ dx, mark: ticks[i] }] : []
    }).sort((a, b) => a.dx - b.dx)
    if (!hits.length) return scrub(start.x)
    if (hits[1] && hits[1].dx - hits[0].dx < 1) return showEvents(e.currentTarget)
    const event = hits[0].mark.event
    jump(event ? locate(data, event) : { seconds: 0 })
  }

  return <div className="ar-range">
    <div ref={rail} className="ar-rail" aria-hidden="true">
      <div className="ar-linebar">
        <div style={{ width: pct(0) }} />
        <b style={{ width: pct(time) }} />
      </div>
      {ticks.map(({ event, seconds, lane }, i) =>
        <span key={i} className={'ar-mark ' + (event ? 'ar-mark-' + event.type : 'ar-live')}
          data-side={event?.type === 'kill' && event.death.killer ? sides[event.death.killer]?.side : undefined}
          data-lane={lane} style={{ left: pct(seconds) }} />)}
    </div>
    <input type="range" min={data.start} max={data.end} step="any" aria-label={label}
      aria-valuetext={valueText} value={time} onPointerDown={begin} onPointerMove={track} onPointerUp={end}
      onLostPointerCapture={() => { gesture.current = null }}
      onChange={e => { if (!gesture.current) seek(e.currentTarget.valueAsNumber) }} />
  </div>
}
