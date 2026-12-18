import { untimedStats, type UntimedStat } from './untimed.ts'
import { bombAt } from './bomb.ts'
import type { Side, Team } from '@/lib/api'
import type { ThrowDetail } from '../throws/types'

export type Target = { seconds?: number; player?: string; floor?: string; eventFloor?: string }
export type Point = [number, number, string]
type Stats = Array<number | null>
// 一行按冻结结束偏移、雷达位置、朝向、血量、C4、装备索引和存活状态排列。
type Sample = [number, Point | null, number | null, number | null, boolean | null, number | null, boolean | null]
type Member = { id: string; side: Side; team: Team; stats: Stats; samples: Sample[] }
export type Gear = {
  armor: number | null; helmet: boolean | null; defuser: boolean | null; gun: string | null; items: string[] | null
}
export type Death = {
  killer: string | null; victim: string | null; seconds: number; weapon: string | null
  cause: 'c4' | 'suicide' | 'kill'; flags: string[]; stats: Record<string, Stats>; point: Point | null; orderUnknown: boolean
}
type Action = {
  event: 'blind' | 'shot' | 'pickup' | 'drop' | 'finish_plant' | 'defuse' | 'explode'
  seconds: number; player: string | null; point: Point | null; target?: string; duration?: number | null
  yaw?: number | null; site?: string; seq?: number
}
export type ReplayData = {
  round: number; rate: number; period: number; start: number; end: number; gaps: string[]
  roundTime: number | null; c4Time: number | null; c4Estimated: boolean
  untimed?: UntimedStat[]
  roster: Member[]; gear: Gear[]; kills: Death[]; events: Action[]; throws: ThrowDetail[]
}
export type Highlight =
  | { type: 'kill'; seconds: number; death: Death }
  | { type: 'throw'; seconds: number; item: ThrowDetail }
  | { type: 'blind'; seconds: number; source: string | null; people: Set<string>; point: Point | null }

export function highlights(data: ReplayData) {
  const result: Highlight[] = data.kills.map(death => ({ type: 'kill', seconds: death.seconds, death }))
  for (const item of data.throws) {
    if (item.seconds !== null && item.seconds <= data.end) result.push({ type: 'throw', seconds: item.seconds, item })
  }
  for (const e of data.events) {
    if (e.event !== 'blind' || !e.target) continue
    const found = result.find(v => v.type === 'blind' && v.seconds === e.seconds && v.source === e.player)
    if (found?.type === 'blind') found.people.add(e.target)
    else result.push({ type: 'blind', seconds: e.seconds, source: e.player, people: new Set([e.target]), point: e.point })
  }
  return result.sort((a, b) => a.seconds - b.seconds)
}

function pose(person: Member, time: number, period: number) {
  const clock = person.samples
  let lo = 0, hi = clock.length
  while (lo < hi) {
    const mid = Math.floor((lo + hi) / 2)
    if (clock[mid][0] <= time) lo = mid + 1
    else hi = mid
  }
  const prev = clock[lo - 1], next = clock[lo]
  const stale = !prev || (time - prev[0] >= period && prev[6] !== false)
  if (stale) return null
  const state: Sample = [...prev]
  const p = prev[1], q = next?.[1]
  if (prev[6] && next?.[6] && p && q && p[2] === q[2] && next[0] - prev[0] <= period + 1e-7) {
    const f = (time - prev[0]) / (next[0] - prev[0])
    state[1] = [p[0] + f * (q[0] - p[0]), p[1] + f * (q[1] - p[1]), p[2]]
    if (prev[2] != null && next[2] != null) state[2] = prev[2] + f * ((next[2] - prev[2] + 540) % 360 - 180)
  }
  return state
}

export function focusAt(data: ReplayData, player: string | undefined, seconds: number, floor?: string) {
  const row = data.roster.find(p => p.id === player)
  return (row && pose(row, seconds, data.period)?.[1]?.[2]) ?? floor ?? 'upper'
}

export function locate(data: ReplayData, h: Highlight): Target {
  if (h.type === 'kill') {
    const seconds = Math.max(0, h.seconds - 5)
    const player = h.death.killer ?? undefined
    return { seconds, player, floor: focusAt(data, player, seconds, h.death.point?.[2]) }
  }
  if (h.type === 'throw') {
    return { seconds: h.seconds, player: h.item.player,
      floor: (!h.item.first && h.item.start?.floor) || focusAt(data, h.item.player, h.seconds) }
  }
  const flash = data.throws.find(t => t.kind === 'flash' && t.player === h.source && t.confirmed && t.endSeconds === h.seconds)
  return { seconds: h.seconds, player: h.source ?? undefined, floor: flash?.end?.floor ?? h.point?.[2] }
}

// 仅使用截至所选时刻的依据。播放、暂停和任意方向拖动共用同一计算。
export function frameAt(data: ReplayData, time: number) {
  const elapsed = data.events.filter(e => e.seconds <= time)
  const { bomb, holder } = bombAt(data, time)
  const kills = data.kills.filter(e => e.seconds <= time)
  const players = data.roster.map(person => {
    const id = person.id
    const sample = pose(person, time, data.period)
    const death = kills.find(k => k.victim === id)
    const dead = !!death || sample?.[6] === false
    const alive = !dead && !!sample?.[6]
    const point = dead ? death?.point : sample?.[1]
    const stats = untimedStats(kills.findLast(k => k.stats[id])?.stats[id] ?? person.stats, data.untimed, id, time)
    // 重叠受闪取最晚的结束时刻，亮度衰减则从仍在生效的最近一次受闪算起。
    let flash = 0, since = Infinity
    if (alive) for (const e of elapsed) {
      if (e.event !== 'blind' || e.duration == null || e.target !== id || e.seconds + e.duration <= time) continue
      flash = Math.max(flash, e.seconds + e.duration - time)
      since = Math.min(since, time - e.seconds)
    }
    const light = flash ? Math.min(1, Math.max(.18, flash / 1.17), Math.max(.36, 1.32 - since * .28)) : 0
    const gear = !dead && sample?.[5] != null ? data.gear[sample[5]] : null
    const c4 = !dead && holder === id
    return { id, team: person.team, side: person.side, point, stats, flash, light, gear, c4, alive, dead,
      hp: dead ? null : sample?.[3], yaw: alive ? sample?.[2] : null, died: death?.seconds }
  })
  const shots = elapsed.filter(e => e.event === 'shot' && time - e.seconds < 0.125)
  const recent = kills.filter(k => time - k.seconds < 5).slice(-4)
  const planted = bomb?.event === 'finish_plant' && time < data.end
  const stopped = time >= data.end || bomb?.event === 'defuse' || bomb?.event === 'explode'
  const clock = stopped ? null : time < 0 ? -time : planted
    ? data.c4Time == null ? null : data.c4Time - (time - bomb.seconds)
    : data.roundTime == null ? null : data.roundTime - time
  return { players, recent, bomb, planted, shots, clock }
}

export type Frame = ReturnType<typeof frameAt>
export type Player = Frame['players'][number]
export function countdown(seconds: number | null) {
  if (seconds == null) return '—'
  const s = Math.max(0, Math.ceil(seconds))
  return Math.floor(s / 60) + ':' + String(s % 60).padStart(2, '0')
}
