import { useTranslation } from 'react-i18next'

import type { Point } from '@/lib/advanced'
import { routePath } from './model'
import { type Pin, Pins } from './Pins'
import { branchLines, type Route, type Variant } from './routeMap'
import { useLabel, useRouteName } from './shared'

type Props = {
  routes: Route[]
  active?: Route
  variant?: Variant
  choose: (route: Route, variant?: Variant) => void
  floor?: string
}

type ArrowProps = { line: Point[]; lit: boolean; muted: boolean; action: () => void }

function Arrow({ line, lit, muted, action, merging }: ArrowProps & { merging: boolean }) {
  const [x, y] = line[line.length - 1]
  const [prevX, prevY] = line[line.length - 2]
  const angle = Math.atan2(y - prevY, x - prevX) * 180 / Math.PI
  // 同点汇合时把两枚箭头分别收回各自的最后一段，避免遮住彼此。
  const inset = merging ? Math.min(32, Math.hypot(y - prevY, x - prevX) / 2) : 0

  const arrowX = 30 * Math.cos(.55), arrowY = 30 * Math.sin(.55)
  const color = lit ? '#fff' : 'var(--t)'
  return (
    <g opacity={muted ? .36 : 1} strokeLinecap="round" onClick={action} className="cursor-pointer" strokeLinejoin="round" fill="none">
      <polyline points={line.join(' ')} stroke="#111" strokeWidth={15} />
      <polyline points={line.join(' ')} stroke={color} strokeWidth={8} />
      <path data-landmark="" transform={`translate(${x}, ${y}) rotate(${angle}) translate(${-inset} 0)`} d={`M0 0 L-${arrowX} -${arrowY} L-${arrowX} ${arrowY} Z`}
        fill={color} stroke="#141414" strokeWidth={2} />
    </g>
  )
}

export function RouteDiagram({ routes, active, variant, choose, floor }: Props) {
  const { t } = useTranslation()
  const label = useLabel()
  const name = useRouteName()
  const pins: Pin[] = []
  const lines: ArrowProps[] = []

  function pin(route: Route, point: Point, caption: string, branch?: Variant, floors?: string) {
    const selected = route === active && (!branch || branch === variant)
    const muted = !!active && (active !== route || (!!branch && !!variant && branch !== variant))
    const { rows } = branch ?? route
    const full = name(rows[0].entry, branch ? 'variant' : 'group')
    pins.push({
      key: JSON.stringify([route.key, branch?.key]), kind: 'route', point, action: () => choose(route, branch),
      selected, muted, title: [full, t('map.rounds', { count: rows.length }), floors].filter(Boolean).join(' · '),
      text: <>
        <span>{caption}</span><strong className="font-mono">{rows.length}</strong>
        {floors && <span className="col-span-2 text-label-sm">{floors}</span>}
      </>,
    })
  }

  for (const route of routes) {
    const current = route.segments.filter((s) => s.floor === floor)
    const entry = route.rows[0].entry
    const path = routePath(entry)
    if (!path) continue
    const lit = active === route
    for (const { line } of current) {
      lines.push({ line, lit, muted: !!active && !lit, action: () => choose(route) })
    }
    if (current.length) {
      const floors = [...new Set(route.segments.map((s) => s.floor))]
      const cross = floors.length > 1
      pin(route, current[0].line[0], cross ? name(entry, 'group') : label(path.group),
        undefined, cross ? floors.map(label).join(' → ') : undefined)
    }
    if (!lit) continue
    for (const { line, owners, variant: owner } of branchLines(route, floor)) {
      const lit = !variant || owners.includes(variant)
      lines.push({ line, lit, muted: !lit, action: () => choose(route, owner) })
    }
    for (const branch of route.variants) {
      const { steps } = routePath(branch.rows[0].entry)!
      const only = steps.length === 1 && steps[0] === path.group
      const segment = only ? current[0] : branch.segments.find((s) => s.floor === floor)
      if (!segment) continue
      // 来路用首个节点，跨层走法用出口。名称按钮可单独选中没有独有线段的走法。
      const last = steps[steps.length - 1]
      const caption = only ? t('map.entryOnly') + ' · ' + label(path.group) : label(last === path.group ? steps[0] : last)
      // 出口在同一分岔起点展开，标签指向各自入口，避开末端箭头。
      const anchor = last === path.group ? segment.line[0] : segment.line[segment.line.length - 2]
      pin(route, anchor, caption, branch)
    }
  }

  // 展开出口可能与另一个一级入口重合。选中组最后画，其他组仍可通过名称切换。
  lines.sort((a, b) => Number(a.lit) - Number(b.lit))
  return (
    <>
      <svg viewBox="0 0 1024 1024" className="map-layer" aria-hidden="true">
        {/* 放大的触控区垫在全部可见线条下面，窄屏交叉处优先点中眼前的那一段。 */}
        {lines.map(({ line, action }, index) => (
          <polyline key={index} points={line.join(' ')} stroke="transparent" vectorEffect="non-scaling-stroke"
            strokeWidth={28} strokeLinejoin="round" fill="none" onClick={action} className="cursor-pointer" />
        ))}
        {lines.map((line, index) => (
          <Arrow key={index} {...line} merging={lines.some((other) => other !== line &&
            String(other.line.at(-1)) === String(line.line.at(-1)))} />
        ))}
      </svg>
      <Pins pins={pins} />
    </>
  )
}
