import type { Team } from './api'

// 回合号一位数补零：R02。
export const roundTag = (round: number) => `R${String(round).padStart(2, '0')}`

// 金额：$4,900。没有人在场时没有人均值，写成 —。
export const money = (value: number | null) => (value === null ? '—' : `$${value.toLocaleString('en-US')}`)

// 击杀与回合结束固定到百分秒，先整体取整再拆分，避免 00:60.00。
export function eventClock(seconds: number): string {
  const ticks = Math.round(Math.max(0, seconds) * 100)
  const two = (n: number) => String(n).padStart(2, '0')
  return `${two(Math.floor(ticks / 6000))}:${two(Math.floor(ticks / 100) % 60)}.${two(ticks % 100)}`
}

// 保留事件与取样时刻的差异。先换算为毫秒，避免边界显示成整秒而和节奏分类矛盾。
export function exactClock(seconds: number): string {
  const ms = Math.round(Math.max(0, seconds) * 1000)
  const mm = String(Math.floor(ms / 60000)).padStart(2, '0')
  const ss = String(Math.floor(ms / 1000) % 60).padStart(2, '0')
  const decimal = String(ms % 1000).padStart(3, '0').replace(/0+$/, '')
  return `${mm}:${ss}${decimal ? '.' + decimal : ''}`
}

// de_dust2 → DUST2
export const mapTitle = (map: string) => map.replace(/^de_/, '').toUpperCase()

// 按浏览器所在时区：中文 12-12 14:20，英文 Dec 12, 14:20。
// 各浏览器自带的英文日期加时间写法不同，所以自己拼。
export function dateTime(iso: string, language: string): string {
  const date = new Date(iso)
  const two = (n: number) => String(n).padStart(2, '0')
  const time = `${two(date.getHours())}:${two(date.getMinutes())}`
  if (language === 'zh') return `${two(date.getMonth() + 1)}-${two(date.getDate())} ${time}`
  return `${date.toLocaleString('en-US', { month: 'short' })} ${date.getDate()}, ${time}`
}

export const otherTeam = (team: Team): Team => (team === 'A' ? 'B' : 'A')
