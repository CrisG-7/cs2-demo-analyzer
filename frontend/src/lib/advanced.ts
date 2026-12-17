import type { Side, Team } from './api'

export type PlayerCard = {
  id: string
  name: string // includes a stable suffix for duplicate names
  // 首杀、首死与全场 K / D / A 独立，null 表示没有可靠记录。
  kills: number | null
  deaths: number | null
  k: number | null
  d: number | null
  a: number | null
  sniper_kills: number | null
  visits: Record<Side, { place: string; rounds: number[]; floor?: 'lower' | 'upper'; area?: string }[]>
  recorded: Record<Utility, number>
}
export type Utility = 'smoke' | 'flash' | 'fire' | 'he'
export type Habit = {
  rounds: number[]
  ct: number[]
  kills: number[]
  deaths: number[]
  utility: Record<Utility, number[]>
  utility_missing: Record<Utility, number[]>
}

export type Point = [number, number] // 1024x1024 radar, even when scaled
export type Location = {
  id: string
  area: string | null
  place?: string | null
  zone: string | null
  floor: string | null
  point: Point | null
  xyz: [number, number, number] | null
}
export type Snapshot = {
  status: 'ok' | 'ended' | 'missing' | 'incomplete' | 'unknown_zone' | 'all_dead'
  target: number
  sampled: number | null
  total: number
  alive: Location[]
  dead: (Location & { seconds: number })[]
}
export type PushEvent = { zone: string; seconds: number; people: string[]; kind: 'solo' | 'team' }
export type Push = {
  reason: 'none' | 'solo' | 'team' | 'missing'
  events: PushEvent[]
  separated?: boolean
  upper?: string[]
}
// 主通道与有序节点都使用 labels 中的稳定标识。目标包点另由 entry.site 给出。
export type RoutePath = { group: string; steps: string[] }
export type Segment = { floor: string; line: Point[] }
export type Entry = {
  path?: RoutePath | null
  approaches?: { id: string; route: string; area: string | null; seconds: number; xyz: [number, number, number] | null }[]
  reason: 'carrier' | 'plant' | 'group' | 'no_entry' | 'missing'
  estimated?: boolean
  seconds: number | null
  site: Team | null // site A/B
  pace: 'fast' | 'normal' | 'slow' | 'no_entry' | 'missing'
  route: string | null
  people: string[]
  snapshot: Snapshot | null
}
export type Evidence = {
  round: number
  end: number
  setup: Record<Side, Snapshot>
  push: Push
  entry: Entry
  opening: { killer: string | null; victim: string | null } | null
  players: Record<string, {
    equipment: 'sniper' | 'other' | 'missing' | 'dead' | 'ended'
    utility: Record<Utility, number | null> | null
    utility_at_least: Utility[]
  }>
}

export type Radar = {
  spawns: { side: Side; floor: string; point: Point }[]
  floors: { id: string; image: string }[]
  zones: string[] // setup order
  pushes: { id: string; floor: string; polygon: Point[] }[]
  routes: { id: string; site: Team; segments: Segment[] }[]
  branches?: (RoutePath & { segments: Segment[] })[]
  sites: { site: Team; floor: string; point: Point }[]
}

export type Advanced = {
  legacy: boolean
  unavailable?: boolean
  habits: Record<string, Habit>
  names: Record<string, string> // both teams
  labels: Record<string, { zh: string; en: string }> // zones, floors, routes, pushes, raw area
  radar: Radar | null
  evidence: Record<number, Evidence>
}
