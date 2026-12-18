import type { Side } from '@/lib/api'
import type { Utility } from '@/lib/advanced'

export type Origin = { x: number; y: number; seconds: number | null; floor: string }
export type FlightPoint = Origin & { seconds: number }
export type Throw = {
  id: string
  round: number
  player: string
  side: Side
  kind: Utility
  weapon: 'flashbang' | 'smokegrenade' | 'incgrenade' | 'molotov' | 'hegrenade' | null
  seconds: number | null
  area: string | null
  place: string | null
  start: Origin | null
  first: boolean
  end: FlightPoint | null
  endSeconds: number | null
  confirmed: boolean
  late: boolean
  expires: number | null
  minimum: boolean
}
export type ThrowDetail = Throw & {
  segments: FlightPoint[][]
  bounces: FlightPoint[]
  gaps: boolean
}

export type ThrowIndex = {
  throws: Throw[]
  missing: { round: number; player: string; side: Side; kind: Utility }[]
}
