import type { Advanced, Entry, Evidence, Location, PushEvent } from '@/lib/advanced'
import type { Report, RoundSummary, Side, Team } from '@/lib/api'
import { entryInRound } from '../timing.ts'

export type MapRound = Evidence & Pick<RoundSummary, 'winner' | 'win_reason'>
export type Filter = { side: Side; buy: 'all' | 'eco' | 'force' | 'full'; pace: boolean }
export type Mode = 'all' | PushEvent['kind']
export type Group = { key: string; rows: MapRound[] }

// 分析端按局给出实际阵营与事件，换边及加时不按局号推断。
export function sample(report: Report, opponent: Team, { side, buy }: Filter) {
  const onSide = report.rounds.filter((r) => r.teams[report.focus].side === side)
  const rows = onSide.filter((r) => {
    const other = r.teams[opponent].buy
    return buy === 'all' || (!r.pistol && (other === buy || (buy === 'force' && other === 'half')))
  }).map(({ round, winner, win_reason }) => {
    const evidence = report.advanced.evidence[round]
    return { ...evidence, entry: entryInRound(evidence), round, winner, win_reason }
  }).sort((a, b) => a.round - b.round)
  return { rows, hasSide: onSide.length > 0 }
}

// 只在空态由用户主动恢复。该阵营存在时仅清经济，整场无有效回合则不提供按钮。
export function restoreFilters(report: Report, filters: Filter): Filter | null {
  const sides = report.rounds.map((r) => r.teams[report.focus].side)
  const side = sides.includes(filters.side) ? filters.side : sides[0]
  return side ? { ...filters, side, buy: 'all' } : null
}

export const percent = (n: number, total: number) => total ? Math.round(n * 100 / total) + '%' : '—'
const byCount = (a: Group, b: Group) => b.rows.length - a.rows.length

export function formations(rows: MapRound[], zones: string[]) {
  type Formation = { count: number[]; rows: MapRound[] }
  const groups = new Map<string, Formation>()
  const excluded: Formation[] = []
  for (const row of rows) {
    const frame = row.setup.CT
    const count = zones.map((zone) => frame.alive.filter((p) => p.zone === zone).length)
    if ((frame.status !== 'ok' && frame.status !== 'all_dead') || !zones.length ||
      count.reduce((a, b) => a + b, 0) !== frame.alive.length) {
      excluded.push({ count: [], rows: [row] })
      continue
    }
    // Nuke 只合并阵型中列，原始区域、报点、楼层仍用于逐人核对。
    if (zones[1] === 'Ramp' && zones[2] === 'Outside') count.splice(1, 2, count[1] + count[2])
    const key = count.join('/')
    const group = groups.get(key) ?? { count, rows: [] }
    group.rows.push(row)
    groups.set(key, group)
  }
  const known = rows.length - excluded.length
  const ordered = [...groups.values()].sort((a, b) =>
    b.rows.length - a.rows.length || a.rows[0].round - b.rows[0].round)
  return { groups: ordered.concat(excluded), known }
}

// 对齐稳定身份，不比较姓名、标签位置、四舍五入后的雷达坐标或阵亡时刻。
// 缺字段时仍能用其他可核实字段说明差异，但不能断言完全相同。
export function comparePositions(rows: MapRound[]) {
  if (rows.length < 2) return null
  const facts = new Map<string, string[]>()
  let roster: string | undefined
  let complete = true
  for (const { setup: { CT: frame } } of rows) {
    const people = [...frame.alive, ...frame.dead]
    const ids = people.map((p) => p.id)
    if (frame.status !== 'ok' && frame.status !== 'all_dead') complete = false
    if (ids.length !== frame.total || !ids.length || new Set(ids).size !== ids.length) complete = false
    else {
      const current = JSON.stringify(ids.sort())
      if (roster && current !== roster) return 'different'
      roster = current
    }
    for (const p of people) {
      const values = ['seconds' in p ? 'dead' : 'alive', p.floor, p.place || p.area,
        p.xyz && JSON.stringify(p.xyz)]
      const known = facts.get(p.id) ?? []
      for (const [i, value] of values.entries()) {
        if (!value) complete = false
        else if (known[i] && known[i] !== value) return 'different'
        else known[i] = value
      }
      facts.set(p.id, known)
    }
  }
  return complete ? 'same' : null
}

export type Place = Partial<Pick<Location, 'place' | 'area' | 'floor' | 'xyz'>>

// 同一张图中，点位无法显示时仍可退到已核实的大区。仅用于取名，不能更改到访与阵型。
export function locationKey({ place, area }: Place, labels: Advanced['labels'], language: 'zh' | 'en') {
  return place && labels[place]?.[language] ? place : area || place
}

// 只在当前语言、同一可见组中比较不同点位。地图与回合详情原有的楼层保留一次。
export function placeName(item: Place, group: Place[], labels: Advanced['labels'], language: 'zh' | 'en',
  fallback: string, showFloor = false) {
  const read = (id?: string | null) => id ? labels[id]?.[language] : undefined
  const key = locationKey(item, labels, language)
  const name = read(key)
  const peers = group.filter((other) => {
    const id = locationKey(other, labels, language)
    return name && id !== key && read(id) === name
  })
  const floor = read(item.floor)
  const byFloor = showFloor || peers.some((p) => read(p.floor) !== floor)
  // 同一地点可能在一组站位里出现多次。大区证据相互冲突时不拿它区分点位。
  const stableArea = (p: Place) => {
    const area = read(p.area)
    if (area && group.every((q) => q.place !== p.place || read(q.area) === area)) return area
  }
  const area = stableArea(item)
  const byArea = area && area !== name && peers.some((p) => {
    const other = stableArea(p)
    return (!byFloor || read(p.floor) === floor) && other && other !== area
  })
  return [name || fallback, byFloor && floor, byArea && area].filter(Boolean).join(' · ')
}

export function destination(entry: Entry) {
  if (entry.reason === 'no_entry' || entry.reason === 'missing') return entry.reason
  return entry.site ? ('to' + entry.site) : 'unknownSite'
}

export function attackGroups(rows: MapRound[]) {
  return ['toA', 'toB', 'no_entry', 'unknownSite', 'missing'].map((key) => ({
    key, rows: rows.filter((r) => destination(r.entry) === key),
  })).filter((g) => g.rows.length)
}

// 早期明细可能仅有最后入口。不能用入口推断此前经过的通道。
export function routePath(entry: Entry) {
  if (!entry.site || entry.reason === 'missing' || entry.reason === 'no_entry') return null
  if (entry.path === undefined && entry.route) return { group: entry.route, steps: [entry.route] }
  return entry.path?.steps.length ? entry.path : null
}

export type RouteGroup = Group & { variants: Group[] }

function grouped(rows: MapRound[], keyOf: (entry: Entry) => string): Group[] {
  const groups = new Map<string, Group>()
  for (const row of rows) {
    const key = keyOf(row.entry)
    const group = groups.get(key) ?? { key, rows: [] }
    group.rows.push(row)
    groups.set(key, group)
  }
  for (const group of groups.values()) group.rows.sort((a, b) => a.round - b.round)
  return [...groups.values()].sort((a, b) => byCount(a, b) || a.rows[0].round - b.rows[0].round)
}

export function routeGroups(rows: MapRound[]): RouteGroup[] {
  const groups = grouped(rows, (entry) => {
    const site = destination(entry)
    return site === 'toA' || site === 'toB' ? site + '/' + (routePath(entry)?.group ?? '') : site
  })
  return groups.map((group) => {
    // 仅同名无细分的路线直达局号。筛选后仅一局也可能有多段证据。
    const expanded = group.rows.some(({ entry }) => {
      const path = routePath(entry)
      return path && (path.steps.length !== 1 || path.steps[0] !== path.group)
    })
    const variants = expanded ? grouped(group.rows, (entry) => JSON.stringify(routePath(entry)!.steps)) : []
    return { ...group, variants }
  })
}

export function pushEvents(row: MapRound, mode: Mode) {
  return row.push.events.filter((e) => mode === 'all' || e.kind === mode)
}

export function pushGroups(rows: MapRound[], ids: string[], mode: Mode) {
  const known = rows.filter((r) => r.push.reason !== 'missing')
  const missing = rows.filter((r) => r.push.reason === 'missing')
  // 每区每局只计一次，同局仍可进其他区域。整体未定的局另列可核实事件。
  const zones = new Map<string, MapRound[]>(ids.map((id) => [id, []]))
  const hits = known.filter((r) => {
    const keys = new Set(pushEvents(r, mode).map((e) => e.zone))
    for (const key of keys) {
      if (!zones.has(key)) zones.set(key, [])
      zones.get(key)!.push(r)
    }
    return keys.size > 0
  })
  const groups = Array.from(zones, ([key, rows]) => ({ key, rows }))
  if (mode === 'all') groups.push({ key: 'none', rows: known.filter((r) => r.push.reason === 'none') })
  return { groups: groups.sort(byCount), hits, known, missing }
}
