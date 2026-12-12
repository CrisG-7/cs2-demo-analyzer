import type { Team } from './api'

// 页面地址。队伍在地址里用小写 a / b。
export const UPLOAD = '/upload'
export const chooseTeam = (id: string) => `/matches/${id}`
export const rosterProgress = (id: string) => `/matches/${id}/progress`
export const analysisProgress = (id: string, team: Team) => `/matches/${id}/${team.toLowerCase()}/progress`
export const report = (id: string, team: Team) => `/matches/${id}/${team.toLowerCase()}`
export const economy = (id: string, team: Team) => `${report(id, team)}/economy`

export function teamFromPath(value: string | undefined): Team | null {
  return value === 'a' ? 'A' : value === 'b' ? 'B' : null
}
