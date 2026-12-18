import { type MouseEvent, useLayoutEffect, useMemo, useRef, useState } from 'react'
import type { Dot, Group, Mode } from './model'

// 与确认画板相同的相对热度色阶。直方图在等比的雷达平面内计算，切换显示语言不重采样。
const RAMP = [
  [34, 78, 252], [29, 160, 255], [19, 226, 242], [89, 244, 167],
  [254, 221, 43], [255, 116, 23], [253, 43, 20], [244, 20, 31],
]
const SIZE = 320
const SCALE = SIZE / 1024

function kernel(radius: number, spread: number) {
  const result: [number, number, number][] = []
  for (let dy = -radius; dy <= radius; dy++) {
    for (let dx = -radius; dx <= radius; dx++) {
      const squared = dx * dx + dy * dy
      if (squared <= radius * radius) result.push([dx, dy, Math.exp(-squared / spread)])
    }
  }
  return result
}
const track = kernel(11, 25)
const fight = kernel(16, 55)

function density(dots: Dot[], mode: Mode) {
  const pixels = new Float32Array(SIZE ** 2)
  const local = new Float32Array(pixels.length)
  const visits = mode === 'visits'
  const spread = mode === 'time' || visits ? track : fight
  let round = -1
  for (const dot of dots) {
    if (visits && dot.round !== round) {
      local.fill(0)
      round = dot.round
    }
    const x = Math.round(dot.x * SCALE)
    const y = Math.round(dot.y * SCALE)
    for (const [dx, dy, w] of spread) {
      const col = x + dx
      const i = col + (y + dy) * SIZE
      if (i < 0 || i >= pixels.length || col < 0 || col >= SIZE) continue
      if (visits) {
        // 同一局在同一位置只贡献一次，停留越久不会改变到访热度。
        if (w > local[i]) {
          pixels[i] += w - local[i]
          local[i] = w
        }
      } else {
        pixels[i] += w * dot.weight
      }
    }
  }
  let max = 0
  for (const v of pixels) max = Math.max(max, v)
  const image = new ImageData(SIZE, SIZE)
  if (!max) return image
  const exponent = visits ? .88 : mode === 'time' ? .52 : .7
  for (let i = 0; i < pixels.length; i++) {
    if (!pixels[i]) continue
    const level = (pixels[i] / max) ** exponent
    const f = level * (RAMP.length - 1)
    const j = Math.min(RAMP.length - 2, Math.floor(f))
    for (let c = 0; c < 3; c++) {
      image.data[i * 4 + c] = RAMP[j][c] + (RAMP[j + 1][c] - RAMP[j][c]) * (f - j)
    }
    image.data[i * 4 + 3] = Math.min(218, level * 420)
  }
  return image
}

type Props = {
  mode: Mode
  dots: Dot[]
  selected?: Group
  floor?: string
  label: string
  tooltip: (group: Group) => string
  onSelect: (group: Group) => void
}

export function HeatCanvas({ mode, dots, selected, floor, label, tooltip, onSelect }: Props) {
  const points = useMemo(() => dots.filter((d) => d.group.floor === floor), [dots, floor])
  const image = useMemo(() => density(points, mode), [points, mode])
  const [hover, setHover] = useState<Dot>()
  const canvas = useRef<HTMLCanvasElement>(null)
  const overlay = useRef<HTMLCanvasElement>(null)

  useLayoutEffect(() => {
    canvas.current?.getContext('2d')?.putImageData(image, 0, 0)
  }, [image])
  useLayoutEffect(() => {
    const ctx = overlay.current?.getContext('2d')
    if (!ctx) return
    ctx.clearRect(0, 0, 1024, 1024)
    const combat = mode === 'kills' || mode === 'deaths'
    if (!combat && !selected) return
    if (!combat) {
      ctx.fillStyle = '#ffb735'
      for (const p of points) if (p.group === selected) ctx.fillRect(p.x - 3, p.y - 3, 6, 6)
    }
    for (const p of points) {
      if (!p.first || (selected && p.group !== selected)) continue
      ctx.beginPath()
      ctx.arc(p.x, p.y, 8, 0, 2 * Math.PI)
      ctx.fillStyle = '#fff'
      ctx.fill()
      ctx.lineWidth = 2.5
      ctx.strokeStyle = '#090909'
      ctx.stroke()
    }
  }, [points, selected, mode])

  function nearest(event: MouseEvent<HTMLCanvasElement>) {
    const rect = event.currentTarget.getBoundingClientRect()
    const x = (event.clientX - rect.left) * 1024 / rect.width
    const y = (event.clientY - rect.top) * 1024 / rect.height
    let best = 48 ** 2
    let hit
    for (const p of points) {
      const distance = (p.x - x) ** 2 + (p.y - y) ** 2
      if (distance < best) {
        best = distance
        hit = p
      }
    }
    return hit
  }

  return (
    <>
      <canvas ref={canvas} width={SIZE} height={SIZE} className="map-layer pointer-events-none"
        aria-hidden="true" style={{ opacity: selected ? .37 : 1 }} />
      <canvas ref={overlay} width="1024" height="1024" className="map-layer cursor-crosshair" aria-label={label}
        onMouseMove={(e) => setHover(nearest(e))} onMouseLeave={() => setHover(undefined)}
        onClick={(e) => {
          setHover(undefined)
          const point = nearest(e)
          if (point) onSelect(point.group)
        }} />
      {hover && points.includes(hover) && (
        <span className="pointer-events-none absolute z-10 max-w-1/2 -translate-x-1/2 border border-border-strong bg-bg px-2 py-1 text-label wrap-anywhere"
          style={{ left: Math.min(74, Math.max(26, hover.x / 10.24)) + '%',
            top: hover.y / 10.24 + '%', transform: hover.y > 360 ? 'translateY(calc(-100% - 8px))' : 'translateY(8px)' }}>
          {tooltip(hover.group)}
        </span>
      )}
    </>
  )
}
