import type { Advanced, Point } from '@/lib/advanced'
import { placeName } from '../positions/model.ts'
import type { RoundSummary, Side, Team } from '@/lib/api'

export type Mode = 'visits' | 'time' | 'kills' | 'deaths'
export type Filters = {
  mode: Mode
  side: 'all' | Side
  round: number
  buy: 'all' | 'pistol' | 'eco' | 'limited' | 'full'
  more: boolean
}
export const resetFilters = { side: 'all', round: 0, buy: 'all' } as const
export const defaults: Filters = { ...resetFilters, mode: 'visits', more: false }
type Place = { floor: string | null; area: string | null; place: string | null }
type Sample = [x: number, y: number, duration: number]
type Visit = Place & {
  seconds: number
  partial: boolean
  samples: Sample[]
}
type Fight = Place & {
  mode: 'kills' | 'deaths'
  seq: number
  seconds: number | null
  outside: boolean
  unlocated: boolean
  other: string | null
  cause: 'kill' | 'suicide' | 'c4'
  point: Point | null
}
type HeatRound = {
  round: number
  side: Side
  replay: boolean
  visits: Visit[]
  events: Fight[]
  unknown: Mode[]
  complete: boolean
  possible?: string[]
  coverage: [number, number][]
}
export type HeatData = { id: string; team: Team; rounds: HeatRound[]; radar: boolean }
export type Row = {
  round: number
  side: Side
  replay: boolean
  seconds: number | null
  partial?: boolean
  duration?: number
  event?: Fight
}
export type Group = Place & {
  key: string
  rows: Row[]
  duration: number
  missing: number
  missingRounds: number[]
  value: number
}
export type Dot = {
  x: number
  y: number
  round: number
  weight: number
  first: boolean
  group: Group
}

export function filterRounds(data: HeatData, rounds: RoundSummary[], filters: Filters) {
  const { side, round, buy } = filters
  const other = data.team === 'A' ? 'B' : 'A'
  const buys = new Map(rounds.map((r) => [r.round, r.teams[other].buy]))
  return data.rounds.filter((r) => {
    if ((side !== 'all' && side !== r.side) || (round && r.round !== round)) return false
    const value = buys.get(r.round)
    return buy === 'all' || (buy === 'limited' ? value === 'force' || value === 'half' : value === buy)
  })
}

// ID 与楼层都属于点位身份。已知交火坐标无法细分时，只按可核实的大区展示。
// 缺少本人坐标的事件独立放在末尾，不挪用受害者坐标或报点中心。
export function rank(rows: HeatRound[], mode: Mode) {
  const byId = new Map<string, Group>()
  const dots: Dot[] = []
  const combat = mode === 'kills' || mode === 'deaths'
  const partial = rows.filter((r) => combat ? r.unknown.includes(mode) : !r.complete)
  function groupOf(p: Place, unlocated = false) {
    const key = unlocated ? 'missing' : JSON.stringify([p.floor, p.place, p.place ? null : p.area])
    let group = byId.get(key)
    if (!group) {
      group = {
        key, floor: p.floor, area: p.area, place: p.place, rows: [], duration: 0, value: 0,
        missing: 0, missingRounds: [],
      }
      byId.set(key, group)
    } else if (group.area !== p.area) {
      group.area = null
    }
    return group
  }

  for (const { round, side, replay, visits, events } of rows) {
    if (combat) {
      for (const event of events) {
        if (event.mode !== mode) continue
        const group = groupOf(event, event.unlocated)
        group.rows.push({ round, side, replay, seconds: event.seconds, event })
        if (event.point) {
          const [x, y] = event.point
          dots.push({ x, y, round, weight: 1, first: true, group })
        }
      }
    } else {
      for (const visit of visits) {
        const duration = visit.samples.reduce((sum, sample) => sum + sample[2], 0)
        if (mode === 'time' && !duration) continue
        const group = groupOf(visit)
        group.duration += duration
        group.rows.push({ round, side, replay, seconds: visit.seconds, partial: visit.partial, duration })
        visit.samples.forEach(([x, y, dt], i) => {
          dots.push({ x, y, round, weight: mode === 'time' ? dt : 1, first: i === 0, group })
        })
      }
    }
  }
  const groups = [...byId.values()]
  for (const group of groups) {
    group.value = mode === 'time' ? group.duration : group.rows.length
    if (!combat && group.place) {
      const visited = new Set(group.rows.map((row) => row.round))
      // 未到访时，只有整帧缺失或位置可能属于本点才扣该局。明确到访不受影响。
      for (const r of partial) {
        if (!visited.has(r.round) && (!r.possible || r.possible.includes(group.place))) {
          group.missingRounds.push(r.round)
        }
      }
      group.missing = group.missingRounds.length
    }
  }
  groups.sort((a, b) => Number(a.key === 'missing') - Number(b.key === 'missing')
    || b.value - a.value || (mode === 'visits' ? b.duration - a.duration : 0))
  return { groups, dots, combat, partial, count: rows.length }
}
export type Rankings = ReturnType<typeof rank>

// 精确报点和大区有时翻译相同。只给大区加说明，切语言不改变键或所选记录。
export function groupLabel(group: Group, groups: Group[], labels: Advanced['labels'], language: 'zh' | 'en',
  missing: string, unknown: string) {
  if (group.key === 'missing') return missing
  const peers = groups.filter((p) => p.key !== 'missing' && !!p.place === !!group.place)
  const display = placeName(group, peers, labels, language, unknown)
  const area = group.area && labels[group.area]?.[language]
  if (!group.place && area && groups.some((p) => p.place && labels[p.place]?.[language] === area)) {
    return display + (language === 'zh' ? ' · 大区' : ' · Area')
  }
  return display
}

export function totalLabel(value: number, mode: Mode) {
  if (mode !== 'time') return String(value)
  if (value > 0 && value < 1) return '<1s'
  const s = Math.round(value)
  return [Math.floor(s / 60), s % 60].map((v) => String(v).padStart(2, '0')).join(':')
}

export function replayAt(row: Row) {
  if (!row.replay || row.seconds === null || row.event?.outside) return null
  return row.event ? Math.max(0, row.seconds - 5) : row.seconds
}
