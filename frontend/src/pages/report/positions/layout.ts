import type { Point } from '@/lib/advanced'

export type Box = { x: number; y: number; w: number; h: number }
export type Metrics = { size: number; landmarks: Box[]; labels: { w: number; h: number }[] }

const gap = 3

function intersects(a: Box, b: Box) {
  return a.x < b.x + b.w + gap && a.x + a.w + gap > b.x && a.y < b.y + b.h + gap && a.y + a.h + gap > b.y
}

// 以真实坐标为中心，遇到密集点或包点文字时，检查相邻矩形各边的最近空位。
// 坐标保持不变，移开的编号或标签另画引线。
export function place(pins: { point: Point }[], { size, labels, landmarks }: Metrics) {
  const taken = [...landmarks]
  return pins.map(({ point }, i) => {
    const x = point[0] * size / 1024, y = point[1] * size / 1024
    const { w, h } = labels[i]
    const xs = [x - w / 2, ...taken.flatMap(b => [b.x - w - gap, b.x + b.w + gap])]
    const ys = [y - h / 2, ...taken.flatMap(b => [b.y - h - gap, b.y + b.h + gap])]
    let best = { x: 0, y: 0, w, h }
    let score = Infinity
    for (const left of xs) {
      for (const top of ys) {
        const box = {
          x: Math.max(3, Math.min(left, size - w - 3)),
          y: Math.max(3, Math.min(top, size - h - 3)), w, h,
        }
        const distance = Math.hypot(box.x + w / 2 - x, box.y + h / 2 - y)
        if (distance >= score) continue
        const cost = distance + taken.filter(b => intersects(b, box)).length * size
        if (cost < score) {
          score = cost
          best = box
        }
      }
      if (!score) break
    }
    taken.push(best)
    return { ...best, anchorX: x, anchorY: y }
  })
}
