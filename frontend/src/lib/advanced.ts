import type { Side, Team } from './api'

export type PlayerCard = {
  id: string
  name: string // includes a stable suffix for duplicate names
  role: 'sniper' | 'opener' | 'other'
  openers: number
  kills: number
  deaths: number
  sniper: number | null
  observed: number
  utility: Utility[]
  used: number
  recorded: Record<Utility, number>
  zones: string[]
  held: number
  located: number
}
export type Utility = 'smoke' | 'flash' | 'fire' | 'he'
export type Habit = {
  rounds: number[]
  ct: number[]
  alive: number[]
  dead: number[]
  ended: number[] // round ended before 20s, still alive
  missing: number[] // position not recorded
  unlocated: number[] // alive, unknown zone
  zones: Record<string, number[]>
  sniper: number[]
  equipment_missing: number[]
  equipment_dead: number[]
  equipment_ended: number[]
  kills: number[]
  deaths: number[]
  utility: Record<Utility, number[]>
  utility_missing: Record<Utility, number[]>
}

export type Point = [number, number] // 1024x1024 radar, even when scaled
export type Location = {
  id: string
  area: string | null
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
export type PushEvent = { zone: string; seconds: number; people: string[] }
export type Push = {
  reason: 'push' | 'none' | 'solo' | 'separate' | 'different' | 'staggered' | 'missing'
  events: PushEvent[] // push: first trigger(s), otherwise counterexamples
}
export type Entry = {
  approaches?: { id: string; route: string; area: string | null; seconds: number; xyz: [number, number, number] | null }[]
  reason: 'carrier' | 'plant' | 'group' | 'no_entry' | 'missing'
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
  opening: { killer: string; victim: string } | null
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
  routes: { id: string; site: Team; segments: { floor: string; line: Point[] }[] }[]
  sites: { site: Team; floor: string; point: Point }[]
}

export type Advanced = {
  legacy: boolean
  habits: Record<string, Habit>
  names: Record<string, string> // both teams
  labels: Record<string, { zh: string; en: string }> // zones, floors, routes, pushes, raw area
  radar: Radar | null
  evidence: Record<number, Evidence>
}
