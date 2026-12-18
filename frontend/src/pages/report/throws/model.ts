import type { Utility } from '@/lib/advanced'
import type { Side } from '@/lib/api'
import type { Origin, Throw } from './types'

export type Mode = 'start' | 'end'
export type Filters = {
  player: string
  side: Side | ''
  round: number
  phase: number
  kind: Utility | ''
}

export const defaults: Filters = { player: '', side: '', round: 0, phase: 0, kind: '' }

export function phase(seconds: number | null) {
  return seconds == null || seconds < 0 ? 0 : seconds < 20 ? 1 : seconds < 60 ? 2 : 3
}

export function matches(f: Filters, event: Pick<Throw, 'player' | 'side' | 'round'>) {
  return (!f.side || event.side === f.side) && (!f.player || event.player === f.player)
    && (!f.round || event.round === f.round)
}

export function grid(point: Origin | null) {
  return point ? String.fromCharCode(65 + Math.floor(point.x / 64)) + (Math.floor(point.y / 64) + 1) : '—'
}

export function distance(p: Origin | null, q: Origin) {
  return p && p.floor === q.floor ? Math.hypot(p.x - q.x, p.y - q.y) : Infinity
}

export function closest(items: Throw[], mode: Mode, p: Origin) {
  let nearest: Throw | undefined
  let d = 35
  for (const item of items) {
    const delta = distance(item[mode], p)
    if (delta < d) {
      d = delta
      nearest = item
    }
  }
  return nearest
}

export function inCircle(items: Throw[], mode: Mode, center: Origin | null) {
  return center ? items.filter((item) => distance(item[mode], center) <= 36) : items
}

export const pad = (n: number) => String(n).padStart(2, '0')
export const roundLabel = (n: number) => 'R' + pad(n)

export function time(t: number | null) {
  if (t == null) return '—'
  const n = Math.round(t * 100)
  return pad(Math.floor(n / 6000)) + ':' + pad(Math.floor(n / 100) % 60) + '.' + pad(n % 100)
}

export function useLabels(en: boolean) {
  const tx = (zh: string, english: string) => en ? english : zh
  const kinds = {
    '': tx('全部', 'All'), smoke: tx('烟雾弹', 'Smoke'), flash: tx('闪光弹', 'Flash'),
    fire: tx('燃烧类', 'Fire'), he: tx('高爆', 'HE'),
  }
  const titles = {
    smokegrenade: kinds.smoke, flashbang: kinds.flash, hegrenade: tx('高爆手雷', 'HE grenade'),
    incgrenade: tx('燃烧弹', 'Incendiary'), molotov: tx('燃烧瓶', 'Molotov'),
  }
  return {
    tx, kinds, weapon: (item: Throw) => item.weapon ? titles[item.weapon] : kinds[item.kind],
    phases: [tx('全部时段', 'Any time'), tx('开局 20 秒内', 'First 20s'), tx('20 至 60 秒', '20–60s'), tx('60 秒起', '60s or later')],
    modes: { start: tx('投掷点分布', 'Origins'), end: tx('落点分布', 'Landings') },
  }
}

export type Labels = ReturnType<typeof useLabels>
