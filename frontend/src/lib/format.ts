import type { Team } from './api'

// 回合号一位数补零：R02。
export const roundTag = (round: number) => `R${String(round).padStart(2, '0')}`

// 金额：$4,900。没有人在场时没有人均值，写成 —。
export const money = (value: number | null) => (value === null ? '—' : `$${value.toLocaleString('en-US')}`)

// 从冻结时间结束算起的时间：1:12。
export function clock(seconds: number): string {
  const whole = Math.max(0, Math.floor(seconds))
  return `${Math.floor(whole / 60)}:${String(whole % 60).padStart(2, '0')}`
}

// de_dust2 → DUST2
export const mapTitle = (map: string) => map.replace(/^de_/, '').toUpperCase()

// 按浏览器所在时区：中文 12-12 14:20，英文 Dec 12, 14:20（separator 是日期和时间之间的部分）。
// 各浏览器自带的英文日期加时间写法不同，所以自己拼。
export function dateTime(iso: string, language: string, separator = ', '): string {
  const date = new Date(iso)
  const two = (n: number) => String(n).padStart(2, '0')
  const time = `${two(date.getHours())}:${two(date.getMinutes())}`
  if (language === 'zh') return `${two(date.getMonth() + 1)}-${two(date.getDate())} ${time}`
  return `${date.toLocaleString('en-US', { month: 'short' })} ${date.getDate()}${separator}${time}`
}

export const otherTeam = (team: Team): Team => (team === 'A' ? 'B' : 'A')
