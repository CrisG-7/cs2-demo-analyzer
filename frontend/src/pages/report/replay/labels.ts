type Marker = { x: number; y: number; width: number }
type Box = { left: number; top: number; right: number; bottom: number }

// 先放选中者，再放携包人和其他人。候选偏移按 Arena 的顺序尝试，宽度取实际姓名渲染值。
export function labelPositions(points: Marker[], size: number, obstacles: Box[] = []) {
  const placed = [...obstacles]
  const gap = Math.max(11, size * .024) + 3
  return points.map(({ x, y, width }) => {
    if (!width) return null
    const right = gap, left = -width - gap, middle = -width / 2
    const options = [
      [right, -9], [left, -9], [middle, -gap - 18], [middle, gap],
      [right, gap], [left, gap], [right, -gap - 18], [left, -gap - 18],
      [middle, gap + 19], [middle, -gap - 38],
    ]
    for (const [dx, dy] of options) {
      const x0 = x + dx, y0 = y + dy, x1 = x0 + width, y1 = y0 + 19
      if (x0 < 0 || x1 > size - 2 || y0 < 0 || y1 > size - 3) continue
      if (placed.some(b => b.left < x1 && b.right > x0 && b.top < y1 && b.bottom > y0)) continue
      if (points.some(p => p.x > x0 - gap && p.x < x1 + gap && p.y > y0 - gap && p.y < y1 - 2 + gap)) continue
      placed.push({ left: x0, top: y0, right: x1, bottom: y1 })
      return { dx, dy }
    }
    return null
  })
}
