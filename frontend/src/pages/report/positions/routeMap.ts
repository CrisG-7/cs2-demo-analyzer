import type { Radar, Segment } from '@/lib/advanced'
import { type Group, type MapRound, routeGroups, routePath } from './model.ts'

export type Variant = Group & { segments: Segment[] }
export type Route = Variant & { variants: Variant[] }
export type Selection = { group: string; variant?: string }

// 名称和楼层只用于展示；分组与选择使用稳定路径。雷达缺段时，列表仍保留全部样本。
export function routePlan(rows: MapRound[], radar: Radar | null): Route[] {
  return routeGroups(rows).map((group) => {
    const { entry } = group.rows[0]
    const id = routePath(entry)?.group
    const main = radar?.routes.find((r) => r.id === id && r.site === entry.site)
    const variants = group.variants.map((variant) => {
      const branch = radar?.branches?.find((r) => r.group === id && JSON.stringify(r.steps) === variant.key)
      return { ...variant, segments: branch?.segments ?? [] }
    })
    return { ...group, segments: main?.segments ?? [], variants }
  })
}

export function selectRoute(current?: Selection, group?: Route, variant?: Variant): Selection | undefined {
  if (!group) return
  if (current?.group === group.key && (!variant || current.variant === variant.key)) {
    return current.variant ? { group: group.key } : undefined
  }
  return variant ? { group: group.key, variant: variant.key } : { group: group.key }
}

// 同层同向共用段只画一次，只能选择整组。独有段与其标签、列表指向同一个走法。
export function branchLines(route: Route, floor?: string) {
  const lines = new Map<string, { segment: Segment; owners: Variant[] }>()
  for (const variant of route.variants) {
    for (const segment of variant.segments) {
      if (floor !== segment.floor) continue
      const key = JSON.stringify(segment.line)
      const item = lines.get(key) ?? { segment, owners: [] }
      if (!item.owners.includes(variant)) item.owners.push(variant)
      lines.set(key, item)
    }
  }
  return [...lines.values()].map(({ segment, owners }) => ({
    ...segment, owners, variant: owners.length === 1 ? owners[0] : undefined,
  }))
}
